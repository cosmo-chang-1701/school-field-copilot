"""種子資料測試。"""

import json
import sqlite3
from collections.abc import Iterator
from datetime import date, timedelta

import pytest

from app import db
from app.seed import seed
from app.seed_data import GLOSSARY

TODAY = date(2030, 6, 15)


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    """已初始化結構的記憶體資料庫。"""
    connection = db.connect(":memory:")
    db.init_schema(connection)
    yield connection
    connection.close()


def test_seed_is_idempotent(conn: sqlite3.Connection) -> None:
    """第二次執行不新增任何資料。"""
    first = seed(conn, today=TODAY)
    second = seed(conn, today=TODAY)

    assert all(first[table] > 0 for table in db.TABLES)
    assert second == dict.fromkeys(db.TABLES, 0)


def test_seed_time_distribution(conn: sqlite3.Connection) -> None:
    """恰 1 份文件超過 180 天，且 7 日內至少 8 筆提問。"""
    seed(conn, today=TODAY)

    stale = conn.execute(
        "SELECT COUNT(*) FROM documents WHERE published_date < ?",
        ((TODAY - timedelta(days=180)).isoformat(),),
    ).fetchone()[0]
    recent = conn.execute(
        "SELECT COUNT(*) FROM questions WHERE substr(created_at, 1, 10) >= ?",
        ((TODAY - timedelta(days=7)).isoformat(),),
    ).fetchone()[0]

    assert stale == 1
    assert recent >= 8


def test_seed_keeps_user_changes(conn: sqlite3.Connection) -> None:
    """使用者改過的文件與術語不被覆寫。"""
    seed(conn, today=TODAY)
    with conn:
        conn.execute("UPDATE documents SET content = '改過的內容', status = 'archived'")
        conn.execute("UPDATE glossary SET target_term = '自訂用詞'")

    seed(conn, today=TODAY)

    rows = conn.execute("SELECT DISTINCT content, status FROM documents").fetchall()
    assert [tuple(row) for row in rows] == [("改過的內容", "archived")]
    targets = conn.execute("SELECT DISTINCT target_term FROM glossary").fetchall()
    assert [row[0] for row in targets] == ["自訂用詞"]


def test_seed_citations_match_chunks(conn: sqlite3.Connection) -> None:
    """引文指向真實分塊，拒答則沒有答案與引文。"""
    seed(conn, today=TODAY)

    for question in conn.execute("SELECT * FROM questions"):
        answer = json.loads(question["answer_json"])
        citations = json.loads(question["citations_json"])
        if question["refused"]:
            assert answer == [] and citations == []
            continue
        ids = {citation["id"] for citation in citations}
        assert answer and ids
        assert all(set(sentence["citation_ids"]) <= ids for sentence in answer)
        for citation in citations:
            chunk = conn.execute(
                "SELECT c.*, d.title FROM chunks c JOIN documents d"
                " ON d.id = c.document_id WHERE c.id = ?",
                (citation["chunk_id"],),
            ).fetchone()
            assert citation["quote"] in chunk["content"]
            assert (
                citation["document_id"],
                citation["document_title"],
                citation["section_path"],
            ) == (chunk["document_id"], chunk["title"], chunk["section_path"])


def test_seed_events_reference_seed_rows(conn: sqlite3.Connection) -> None:
    """事件內容符合約定的 JSON 形狀。"""
    seed(conn, today=TODAY)

    for event in conn.execute("SELECT event_type, payload_json FROM events"):
        payload = json.loads(event["payload_json"])
        if event["event_type"] == "question_asked":
            assert set(payload) == {"question_id", "refused"}
        elif event["event_type"] == "answer_feedback":
            expected = {"question_id", "rating"}
            if payload["rating"] == "helpful":
                assert payload["saved_minutes"] in (5, 10, 15, 30)
                expected.add("saved_minutes")
            assert set(payload) == expected
        else:
            assert event["event_type"] == "draft_exported"
            assert payload["format"] in ("md", "line")
            assert payload["saved_minutes"] == 15


def test_seed_timestamps_are_relative_to_today(conn: sqlite3.Connection) -> None:
    """合成資料時間皆早於指定的今天。"""
    seed(conn, today=TODAY)

    for table in ("questions", "drafts", "audit_log", "events"):
        latest = conn.execute(f"SELECT MAX(created_at) FROM {table}").fetchone()[0]
        assert latest < TODAY.isoformat()


def test_seed_draft_dates(conn: sqlite3.Connection) -> None:
    """紀錄與週報的日期在過去，通知的活動日期在未來。"""
    seed(conn, today=TODAY)

    for draft in conn.execute("SELECT * FROM drafts"):
        day = date.fromisoformat(json.loads(draft["input_payload_json"])["date"])
        assert f"日期：{day.isoformat()}" in draft["content"]
        if draft["draft_type"] == "parent_notice":
            assert day > TODAY
        else:
            assert day < TODAY


def test_seed_audit_logs_start_with_create(conn: sqlite3.Connection) -> None:
    """每份草稿的稽核紀錄以 create 開頭，時間遞增且符合草稿時間。"""
    seed(conn, today=TODAY)

    drafts = conn.execute("SELECT * FROM drafts").fetchall()
    assert drafts
    for draft in drafts:
        rows = conn.execute(
            "SELECT action, actor_role, created_at FROM audit_log"
            " WHERE entity_type = 'draft' AND entity_id = ? ORDER BY id",
            (draft["id"],),
        ).fetchall()
        times = [row["created_at"] for row in rows]
        assert rows[0]["action"] == "create"
        assert rows[0]["actor_role"] == draft["created_by_role"]
        assert [row["action"] for row in rows].count("create") == 1
        assert times == sorted(set(times))
        assert (times[0], times[-1]) == (draft["created_at"], draft["updated_at"])


def test_glossary_replacements_do_not_cascade() -> None:
    """來源詞不出現在任何目標詞中，避免已正確的用詞再被替換。"""
    assert not [
        source
        for source, _, _ in GLOSSARY
        if any(source in target for _, target, _ in GLOSSARY)
    ]
