"""看板指標測試：直接寫入資料列建立情境。"""

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import db
from app.services.metrics import compute_metrics

_NOW = datetime(2030, 1, 15, 12, 0, 0, tzinfo=timezone.utc)


def _stamp(moment: datetime) -> str:
    """轉成資料庫使用的時間格式。"""
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _add_question(
    conn: sqlite3.Connection,
    *,
    refused: bool = False,
    cited: bool = True,
    is_seed: bool = False,
    created_at: str | None = None,
) -> int:
    """寫入一筆提問並回傳 id。"""
    with conn:
        cursor = conn.execute(
            "INSERT INTO questions (query, confidence, refused, answer_json,"
            " citations_json, role, is_seed, created_at)"
            " VALUES ('測試問題', 'high', ?, '[]', ?, 'teacher', ?, ?)",
            (
                int(refused),
                db.dumps([{"id": "c1"}] if cited else []),
                int(is_seed),
                created_at or db.utc_now(),
            ),
        )
    return cursor.lastrowid


def _add_unanswered(
    conn: sqlite3.Connection, question_id: int, *, status: str = "open"
) -> None:
    """寫入一筆未解問題。"""
    with conn:
        conn.execute(
            "INSERT INTO unanswered_questions (question_id, query, normalized_query,"
            " status, created_at, updated_at) VALUES (?, '測試問題', ?, ?, ?, ?)",
            (question_id, f"測試{question_id}", status, db.utc_now(), db.utc_now()),
        )


def _add_draft(
    conn: sqlite3.Connection, status: str, *, is_seed: bool = False
) -> None:
    """寫入一筆指定狀態的草稿。"""
    with conn:
        conn.execute(
            "INSERT INTO drafts (title, draft_type, risk_level, input_payload_json,"
            " content, source_document_ids_json, glossary_replacements_json, status,"
            " created_by_role, is_seed, created_at, updated_at)"
            " VALUES ('測試草稿', 'activity_record', 'low', '{}', '內容', '[]', '[]',"
            " ?, 'teacher', ?, ?, ?)",
            (status, int(is_seed), db.utc_now(), db.utc_now()),
        )


def _add_event(
    conn: sqlite3.Connection, payload: dict[str, object], *, is_seed: bool = False
) -> None:
    """寫入一筆事件。"""
    with conn:
        conn.execute(
            "INSERT INTO events (event_type, role, payload_json, is_seed, created_at)"
            " VALUES ('answer_feedback', 'teacher', ?, ?, ?)",
            (db.dumps(payload), int(is_seed), db.utc_now()),
        )


def _clear(conn: sqlite3.Connection) -> None:
    """清掉指標用到的資料表。"""
    with conn:
        for table in ("unanswered_questions", "questions", "drafts", "events"):
            conn.execute(f"DELETE FROM {table}")


def _get(client: TestClient, query: str = "") -> dict:
    """讀取指標。"""
    response = client.get(f"/api/metrics{query}")
    assert response.status_code == 200
    return response.json()


def test_empty_data_returns_zero_and_null(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """沒有資料時計數為 0、比率為 null。"""
    _clear(api_conn)

    body = _get(client)

    assert body["include_seed"] is True
    assert body["questions_last_7_days"] == 0
    assert body["open_unanswered"] == 0
    assert body["saved_minutes"] == 0
    assert body["cited_answer_rate"] is None
    assert body["refusal_rate"] is None
    assert body["draft_approval_rate"] is None


def test_new_rows_are_reflected_immediately(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """新增提問或事件後，下一次請求立即反映。"""
    _clear(api_conn)

    _add_question(api_conn)
    first = _get(client)
    refused_id = _add_question(api_conn, refused=True, cited=False)
    _add_unanswered(api_conn, refused_id)
    _add_event(api_conn, {"saved_minutes": 10})
    second = _get(client)
    _add_event(api_conn, {"saved_minutes": 5})
    third = _get(client)

    assert first["questions_last_7_days"] == 1
    assert (first["cited_answer_rate"], first["refusal_rate"]) == (1.0, 0.0)
    assert second["questions_last_7_days"] == 2
    assert (second["cited_answer_rate"], second["refusal_rate"]) == (0.5, 0.5)
    assert second["open_unanswered"] == 1
    assert (second["saved_minutes"], third["saved_minutes"]) == (10, 15)


def test_draft_approval_rate_counts_only_decided_drafts(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """草稿與待審狀態不列入分母。"""
    _clear(api_conn)
    for status in ("draft", "pending_review"):
        _add_draft(api_conn, status)
    assert _get(client)["draft_approval_rate"] is None

    for status in ("approved", "self_confirmed", "exported", "rejected"):
        _add_draft(api_conn, status)

    assert _get(client)["draft_approval_rate"] == 0.75


def test_only_open_unanswered_are_counted(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """已結案的未解問題不計。"""
    _clear(api_conn)
    for status in ("open", "resolved", "dismissed"):
        _add_unanswered(api_conn, _add_question(api_conn), status=status)

    assert _get(client)["open_unanswered"] == 1


def test_events_without_saved_minutes_count_as_zero(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """缺少或為 null 的 saved_minutes 視為 0。"""
    _clear(api_conn)
    _add_event(api_conn, {})
    _add_event(api_conn, {"saved_minutes": None})
    assert _get(client)["saved_minutes"] == 0

    _add_event(api_conn, {"saved_minutes": 30})

    assert _get(client)["saved_minutes"] == 30


def test_include_seed_false_excludes_seed_rows(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """include_seed=false 時所有指標只計實際操作資料。"""
    _clear(api_conn)
    seed_id = _add_question(api_conn, refused=True, cited=False, is_seed=True)
    _add_unanswered(api_conn, seed_id)
    _add_draft(api_conn, "rejected", is_seed=True)
    _add_event(api_conn, {"saved_minutes": 30}, is_seed=True)
    _add_question(api_conn)
    _add_draft(api_conn, "approved")
    _add_event(api_conn, {"saved_minutes": 5})

    everything = _get(client)
    real_only = _get(client, "?include_seed=false")

    assert everything["questions_last_7_days"] == 2
    assert everything["open_unanswered"] == 1
    assert everything["saved_minutes"] == 35
    assert everything["draft_approval_rate"] == 0.5
    assert real_only["include_seed"] is False
    assert real_only["questions_last_7_days"] == 1
    assert real_only["cited_answer_rate"] == 1.0
    assert real_only["refusal_rate"] == 0.0
    assert real_only["draft_approval_rate"] == 1.0
    assert real_only["open_unanswered"] == 0
    assert real_only["saved_minutes"] == 5


def test_seven_day_window_boundary(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """恰好 168 小時前計入，再早一秒不計；比率不受期間限制。"""
    _clear(api_conn)
    edge = _NOW - timedelta(hours=168)
    _add_question(api_conn, created_at=_stamp(_NOW))
    _add_question(api_conn, created_at=_stamp(edge))
    _add_question(
        api_conn,
        refused=True,
        cited=False,
        created_at=_stamp(edge - timedelta(seconds=1)),
    )

    result = compute_metrics(api_conn, now=_NOW)

    assert result.generated_at == _stamp(_NOW)
    assert result.questions_last_7_days == 2
    assert result.refusal_rate == pytest.approx(1 / 3)


def test_metrics_read_one_snapshot(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """查詢途中他人寫入，本次結果不受影響。"""
    _clear(api_conn)
    _add_question(api_conn)
    writer = db.connect()
    written = False

    def write_midway(statement: str) -> None:
        """第一次查詢事件表之前，由另一條連線寫入事件。"""
        nonlocal written
        if "FROM events" in statement and not written:
            written = True
            _add_event(writer, {"saved_minutes": 10})

    api_conn.set_trace_callback(write_midway)
    try:
        during = compute_metrics(api_conn)
    finally:
        api_conn.set_trace_callback(None)
        writer.close()

    assert written
    assert during.saved_minutes == 0
    assert compute_metrics(api_conn).saved_minutes == 10
    assert not api_conn.in_transaction
