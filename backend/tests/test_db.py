"""SQLite 資料層測試。"""

import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from app import config, db


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    """已初始化結構的記憶體資料庫。"""
    connection = db.connect(":memory:")
    db.init_schema(connection)
    yield connection
    connection.close()


def _insert_unanswered(conn: sqlite3.Connection, status: str) -> None:
    """寫入一筆提問與對應的未解問題。"""
    question_id = conn.execute(
        "INSERT INTO questions (query, confidence, refused, answer_json,"
        " citations_json, role, created_at)"
        " VALUES ('問題', 'low', 1, '[]', '[]', 'teacher', ?)",
        (db.utc_now(),),
    ).lastrowid
    conn.execute(
        "INSERT INTO unanswered_questions (question_id, query, normalized_query,"
        " status, created_at, updated_at) VALUES (?, '問題', '問題', ?, ?, ?)",
        (question_id, status, db.utc_now(), db.utc_now()),
    )


def test_connect_uses_config_path_and_creates_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """未指定路徑時使用 config.DB_PATH，並自動建立上層目錄與套用 PRAGMA。"""
    target = tmp_path / "nested" / "test.db"
    monkeypatch.setattr(config, "DB_PATH", target)

    connection = db.connect()
    pragmas = [
        connection.execute(f"PRAGMA {name}").fetchone()[0]
        for name in ("journal_mode", "foreign_keys", "busy_timeout")
    ]
    connection.close()

    assert target.exists()
    assert pragmas == ["wal", 1, 5000]


def test_init_schema_is_repeatable(conn: sqlite3.Connection) -> None:
    """重複初始化不出錯，且資料表齊全。"""
    db.init_schema(conn)

    names = {
        row["name"]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    assert names == set(db.TABLES)


def test_foreign_key_enforced(conn: sqlite3.Connection) -> None:
    """指向不存在文件的分塊會被拒絕。"""
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO chunks (document_id, section_path, chunk_index, content,"
            " char_count) VALUES (999, '無', 0, '內文', 2)"
        )


def test_open_unanswered_query_is_unique(conn: sqlite3.Connection) -> None:
    """未結案的正規化問題只能有一筆，已結案者不受限。"""
    _insert_unanswered(conn, "resolved")
    _insert_unanswered(conn, "resolved")
    _insert_unanswered(conn, "open")

    with pytest.raises(sqlite3.IntegrityError):
        _insert_unanswered(conn, "open")


def test_utc_now_format() -> None:
    """時間字串格式固定。"""
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", db.utc_now())
