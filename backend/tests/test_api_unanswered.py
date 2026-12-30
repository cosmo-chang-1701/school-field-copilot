"""未解問題 API 測試。"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

ADMIN = {"X-Demo-Role": "admin"}
QUERY = "火星基地的氧氣存量？"


def _open_item(client: TestClient, query: str = QUERY) -> dict:
    """提出一個不可答問題，回傳對應的 open 紀錄。"""
    assert client.post("/api/questions", json={"query": query}).json()["refused"]
    items = client.get("/api/unanswered?status=open").json()
    return next(item for item in items if item["query"] == query)


def _close(client: TestClient, item_id: int, headers=ADMIN, **body):
    """結案。"""
    body.setdefault("status", "resolved")
    return client.patch(f"/api/unanswered/{item_id}", json=body, headers=headers)


def _snapshot(conn: sqlite3.Connection) -> list[list[tuple]]:
    """未解問題與稽核紀錄的完整內容。"""
    return [
        [tuple(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY id")]
        for table in ("unanswered_questions", "audit_log")
    ]


def test_list_order_and_filter(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """open 在前，再依次數、更新時間、id 遞減；可依狀態篩選。"""
    with api_conn:
        api_conn.execute("DELETE FROM unanswered_questions")
        question_id = api_conn.execute("SELECT MIN(id) FROM questions").fetchone()[0]
        api_conn.executemany(
            "INSERT INTO unanswered_questions (id, question_id, query,"
            " normalized_query, ask_count, status, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, '2026-01-01T00:00:00Z', ?)",
            [
                (i, question_id, f"題{i}", f"題{i}", count, status, updated)
                for i, count, status, updated in (
                    (1, 9, "resolved", "2026-03-01T00:00:00Z"),
                    (2, 1, "open", "2026-02-01T00:00:00Z"),
                    (3, 3, "open", "2026-01-01T00:00:00Z"),
                    (4, 1, "open", "2026-03-01T00:00:00Z"),
                    (5, 1, "open", "2026-02-01T00:00:00Z"),
                    (6, 2, "dismissed", "2026-01-01T00:00:00Z"),
                )
            ],
        )

    def ids(path: str) -> list[int]:
        return [item["id"] for item in client.get(path).json()]

    assert ids("/api/unanswered") == [3, 4, 5, 2, 1, 6]
    assert ids("/api/unanswered?status=dismissed") == [6]
    assert client.get("/api/unanswered?status=x").status_code == 422


def test_is_seed_follows_question(client: TestClient) -> None:
    """種子紀錄為合成資料，實際提問則否。"""
    seeded = client.get("/api/unanswered").json()
    assert seeded and all(item["is_seed"] for item in seeded)

    assert _open_item(client)["is_seed"] is False


@pytest.mark.parametrize(
    ("status", "action"), [("resolved", "resolve"), ("dismissed", "dismiss")]
)
def test_close(
    client: TestClient,
    api_conn: sqlite3.Connection,
    status: str,
    action: str,
) -> None:
    """結案更新欄位、附文件標題並寫入稽核。"""
    item = _open_item(client)

    response = _close(
        client,
        item["id"],
        headers={"X-Demo-Role": "manager"},
        status=status,
        resolution_note="已補充",
        linked_document_id=1,
    )

    body = response.json()
    title = api_conn.execute("SELECT title FROM documents WHERE id = 1").fetchone()[0]
    assert response.status_code == 200
    assert (body["status"], body["resolution_note"]) == (status, "已補充")
    assert (body["linked_document_id"], body["linked_document_title"]) == (1, title)
    audit = api_conn.execute(
        "SELECT action, actor_role, note FROM audit_log"
        " WHERE entity_type = 'unanswered_question' AND entity_id = ?",
        (item["id"],),
    ).fetchall()
    assert [tuple(row) for row in audit] == [(action, "manager", "已補充")]


@pytest.mark.parametrize(
    ("item_offset", "headers", "body", "status", "code"),
    [
        (0, {}, {}, 403, "FORBIDDEN"),
        (0, ADMIN, {"linked_document_id": 9999}, 404, "DOCUMENT_NOT_FOUND"),
        (9999, ADMIN, {}, 404, "UNANSWERED_NOT_FOUND"),
    ],
)
def test_close_failure_keeps_data(
    client: TestClient,
    api_conn: sqlite3.Connection,
    item_offset: int,
    headers: dict,
    body: dict,
    status: int,
    code: str,
) -> None:
    """結案失敗時資料不變。"""
    item_id = _open_item(client)["id"] + item_offset
    before = _snapshot(api_conn)

    response = _close(client, item_id, headers=headers, **body)

    assert response.status_code == status
    assert response.json()["error_code"] == code
    assert _snapshot(api_conn) == before


def test_close_twice(client: TestClient, api_conn: sqlite3.Connection) -> None:
    """已結案再結案回 409；同題再問會新增一筆 open。"""
    item = _open_item(client)
    assert _close(client, item["id"]).status_code == 200
    before = _snapshot(api_conn)

    response = _close(client, item["id"], status="dismissed")

    assert response.status_code == 409
    assert response.json()["error_code"] == "UNANSWERED_ALREADY_CLOSED"
    assert _snapshot(api_conn) == before
    assert _open_item(client)["id"] != item["id"]


@pytest.mark.parametrize("item_id", [0, 2**63])
def test_close_id_out_of_range(client: TestClient, item_id: int) -> None:
    """id 超出範圍回 422。"""
    assert _close(client, item_id).status_code == 422


def test_real_question_restarts_seeded_count(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """併入合成列時次數自 1 起算，之後正常累加。"""
    seeded = next(
        item
        for item in client.get("/api/unanswered?status=open").json()
        if item["ask_count"] > 1
    )
    total = len(client.get("/api/unanswered").json())
    with api_conn:
        api_conn.execute(
            "UPDATE unanswered_questions SET created_at = '2000-01-01T00:00:00Z'"
            " WHERE id = ?",
            (seeded["id"],),
        )

    first = _open_item(client, seeded["query"])
    second = _open_item(client, seeded["query"])

    assert (first["id"], first["ask_count"], first["is_seed"]) == (
        seeded["id"],
        1,
        False,
    )
    assert second["ask_count"] == 2
    assert first["created_at"] > "2000-01-01T00:00:00Z"
    assert second["created_at"] == first["created_at"]
    assert len(client.get("/api/unanswered").json()) == total


def test_feedback_on_seed_question_stays_out_of_real_metrics(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """對合成提問回饋的事件仍屬合成資料。"""
    question_id = api_conn.execute(
        "SELECT MIN(q.id) FROM questions AS q WHERE q.is_seed = 1 AND NOT EXISTS"
        " (SELECT 1 FROM events WHERE event_type = 'answer_feedback'"
        " AND json_extract(payload_json, '$.question_id') = q.id)"
    ).fetchone()[0]

    def saved(query: str = "") -> int:
        return client.get(f"/api/metrics{query}").json()["saved_minutes"]

    before = saved()
    response = client.post(
        f"/api/questions/{question_id}/feedback",
        json={"rating": "helpful", "saved_minutes": 10},
    )

    assert response.status_code == 201
    assert saved() == before + 10
    assert saved("?include_seed=false") == 0
