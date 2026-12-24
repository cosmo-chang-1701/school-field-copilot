"""提問與回饋 API 測試。"""

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import config
from app.services import qa, reranker
from app.services.retriever import NgramBM25Retriever

ANSWERABLE = "事假要提前幾天申請？"
UNANSWERABLE = "火星基地的氧氣存量？"


def _ask(client: TestClient, query: str, **kwargs):
    """送出提問。"""
    return client.post("/api/questions", json={"query": query}, **kwargs)


def _feedback(client: TestClient, question_id: int, **body):
    """送出回饋。"""
    return client.post(f"/api/questions/{question_id}/feedback", json=body)


def _feedback_events(conn: sqlite3.Connection, question_id: int) -> list[dict]:
    """取出指定提問的回饋事件內容。"""
    rows = conn.execute(
        "SELECT payload_json FROM events WHERE event_type = 'answer_feedback'"
        " AND is_seed = 0 ORDER BY id"
    )
    payloads = [json.loads(row["payload_json"]) for row in rows]
    return [p for p in payloads if p["question_id"] == question_id]


def _counts(conn: sqlite3.Connection) -> list[int]:
    """提問、事件與未解問題的筆數。"""
    return [
        conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("questions", "events", "unanswered_questions")
    ]


def test_ask_returns_cited_answer(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """可答問題回 200 與引文，並記下角色。"""
    response = _ask(client, ANSWERABLE, headers={"X-Demo-Role": "manager"})

    body = response.json()
    assert response.status_code == 200
    assert not body["refused"] and body["citations"]
    role = api_conn.execute(
        "SELECT role FROM questions WHERE id = ?", (body["question_id"],)
    ).fetchone()["role"]
    assert role == "manager"


def test_refusal_is_200(client: TestClient) -> None:
    """拒答也是 200。"""
    response = _ask(client, UNANSWERABLE)

    assert response.status_code == 200
    assert response.json()["refused"]


@pytest.mark.parametrize("query", ["", "  ", "？！"])
def test_empty_query(
    client: TestClient, api_conn: sqlite3.Connection, query: str
) -> None:
    """空白或只含標點回 400，且不寫入。"""
    before = _counts(api_conn)
    response = _ask(client, query)

    assert response.status_code == 400
    assert response.json()["error_code"] == "EMPTY_QUERY"
    assert _counts(api_conn) == before


def test_model_unavailable(
    client: TestClient,
    api_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """模型載入失敗回 503，且不寫入提問或事件。"""

    def broken(name: str, cache_dir: object) -> None:
        raise OSError("載入失敗")

    monkeypatch.setattr(reranker, "_create_model", broken)
    monkeypatch.setattr(
        qa.RerankingRetriever,
        "from_connection",
        lambda conn: reranker.RerankingRetriever(
            NgramBM25Retriever.from_connection(conn)
        ),
    )
    before = _counts(api_conn)
    response = _ask(client, ANSWERABLE)

    assert response.status_code == 503
    assert response.json()["error_code"] == "MODEL_UNAVAILABLE"
    assert _counts(api_conn) == before


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"rating": "helpful"}, 5),
        ({"rating": "helpful", "saved_minutes": 30}, 30),
        ({"rating": "unhelpful"}, None),
        ({"rating": "needs_human"}, None),
    ],
)
def test_feedback_writes_event(
    client: TestClient,
    api_conn: sqlite3.Connection,
    body: dict,
    expected: int | None,
) -> None:
    """回饋寫入事件；只有 helpful 帶 saved_minutes。"""
    question_id = _ask(client, ANSWERABLE).json()["question_id"]
    before = _counts(api_conn)
    response = _feedback(client, question_id, **body)

    assert response.status_code == 201
    assert response.json() == {
        "question_id": question_id,
        "rating": body["rating"],
        "saved_minutes": expected,
    }
    payload = {"question_id": question_id, "rating": body["rating"]}
    if expected is not None:
        payload["saved_minutes"] = expected
    assert _feedback_events(api_conn, question_id) == [payload]
    # needs_human 等回饋只多一筆事件，不動其他資料表。
    assert _counts(api_conn) == [before[0], before[1] + 1, before[2]]


def test_feedback_default_follows_config(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """未帶分鐘時採設定值。"""
    monkeypatch.setattr(config, "FEEDBACK_DEFAULT_SAVED_MINUTES", 10)
    question_id = _ask(client, ANSWERABLE).json()["question_id"]

    response = _feedback(client, question_id, rating="helpful")

    assert response.json()["saved_minutes"] == 10


def test_feedback_only_once(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """第二次回饋回 409，事件不增加。"""
    question_id = _ask(client, ANSWERABLE).json()["question_id"]
    assert _feedback(client, question_id, rating="unhelpful").status_code == 201

    response = _feedback(client, question_id, rating="helpful")

    assert response.status_code == 409
    assert response.json()["error_code"] == "FEEDBACK_EXISTS"
    assert len(_feedback_events(api_conn, question_id)) == 1


def test_feedback_unknown_question(client: TestClient) -> None:
    """找不到提問回 404。"""
    response = _feedback(client, 9999, rating="helpful")

    assert response.status_code == 404
    assert response.json()["error_code"] == "QUESTION_NOT_FOUND"


@pytest.mark.parametrize("question_id", [0, 2**63])
def test_feedback_id_out_of_range(client: TestClient, question_id: int) -> None:
    """id 超出範圍回 422。"""
    assert _feedback(client, question_id, rating="helpful").status_code == 422


def test_feedback_rejects_minutes_without_helpful(client: TestClient) -> None:
    """非 helpful 卻帶分鐘回 422。"""
    response = _feedback(client, 1, rating="unhelpful", saved_minutes=5)

    assert response.status_code == 422
