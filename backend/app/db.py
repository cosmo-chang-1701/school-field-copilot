"""SQLite 資料層。

職責：建立連線（WAL、外鍵、busy_timeout）與初始化資料表結構。
規格章節：第 3 節
實作里程碑：M1
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app import config

TABLES: tuple[str, ...] = (
    "documents",
    "chunks",
    "questions",
    "unanswered_questions",
    "drafts",
    "audit_log",
    "events",
    "glossary",
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    doc_version TEXT NOT NULL,
    published_date TEXT NOT NULL,
    owner_role TEXT NOT NULL,
    content TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'needs_update', 'archived')),
    is_seed INTEGER NOT NULL DEFAULT 0 CHECK (is_seed IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    section_path TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    char_count INTEGER NOT NULL,
    UNIQUE (document_id, chunk_index)
);

CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    query TEXT NOT NULL,
    confidence TEXT NOT NULL CHECK (confidence IN ('high', 'medium', 'low')),
    refused INTEGER NOT NULL DEFAULT 0 CHECK (refused IN (0, 1)),
    answer_json TEXT NOT NULL,
    citations_json TEXT NOT NULL,
    role TEXT NOT NULL,
    is_seed INTEGER NOT NULL DEFAULT 0 CHECK (is_seed IN (0, 1)),
    created_at TEXT NOT NULL
);

-- unanswered_questions 沒有 is_seed 欄位：
-- 是否為合成資料由 question_id → questions.is_seed 推得。
CREATE TABLE IF NOT EXISTS unanswered_questions (
    id INTEGER PRIMARY KEY,
    question_id INTEGER NOT NULL REFERENCES questions (id),
    query TEXT NOT NULL,
    normalized_query TEXT NOT NULL,
    ask_count INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'resolved', 'dismissed')),
    resolution_note TEXT,
    linked_document_id INTEGER REFERENCES documents (id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 同一正規化問題只允許一筆未結案紀錄，供原子累加 ask_count。
CREATE UNIQUE INDEX IF NOT EXISTS idx_unanswered_open_query
    ON unanswered_questions (normalized_query)
    WHERE status = 'open';

CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    draft_type TEXT NOT NULL
        CHECK (draft_type IN ('parent_notice', 'activity_record', 'weekly_summary')),
    risk_level TEXT NOT NULL CHECK (risk_level IN ('high', 'low')),
    input_payload_json TEXT NOT NULL,
    content TEXT NOT NULL,
    source_document_ids_json TEXT NOT NULL,
    glossary_replacements_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'pending_review', 'approved', 'rejected',
                          'self_confirmed', 'exported')),
    created_by_role TEXT NOT NULL,
    is_seed INTEGER NOT NULL DEFAULT 0 CHECK (is_seed IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    event_type TEXT NOT NULL,
    role TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    is_seed INTEGER NOT NULL DEFAULT 0 CHECK (is_seed IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS glossary (
    id INTEGER PRIMARY KEY,
    source_term TEXT NOT NULL UNIQUE,
    target_term TEXT NOT NULL,
    note TEXT
);
"""


def connect(
    path: str | Path | None = None, *, check_same_thread: bool = True
) -> sqlite3.Connection:
    """建立 SQLite 連線並套用必要的 PRAGMA；path 為 None 時使用 config.DB_PATH。

    check_same_thread 原樣傳給 sqlite3.connect。
    """
    target = config.DB_PATH if path is None else path
    if str(target) != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(target, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """建立資料表與索引，可重複執行。"""
    conn.executescript(_SCHEMA)


def utc_now() -> str:
    """回傳目前 UTC 時間，格式 YYYY-MM-DDTHH:MM:SSZ。"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """以 BEGIN IMMEDIATE 開啟交易，成功時 commit，例外時 rollback 後重拋。"""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def dumps(value: object) -> str:
    """以保留中文的方式序列化 JSON。"""
    return json.dumps(value, ensure_ascii=False)


def write_audit(
    conn: sqlite3.Connection,
    *,
    entity_type: str,
    entity_id: int,
    action: str,
    actor_role: str,
    note: str = "",
) -> None:
    """寫入一筆稽核紀錄；不自行 commit。"""
    conn.execute(
        "INSERT INTO audit_log (entity_type, entity_id, action, actor_role, note,"
        " created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (entity_type, entity_id, action, actor_role, note, utc_now()),
    )


def write_event(
    conn: sqlite3.Connection,
    *,
    event_type: str,
    role: str,
    payload: dict[str, object],
) -> None:
    """寫入一筆實際操作事件（is_seed = 0）；不自行 commit。"""
    conn.execute(
        "INSERT INTO events (event_type, role, payload_json, is_seed, created_at)"
        " VALUES (?, ?, ?, 0, ?)",
        (event_type, role, dumps(payload), utc_now()),
    )
