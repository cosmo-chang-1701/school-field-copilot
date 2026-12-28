"""MCP server 行為測試；以字面檢索取代模型，不連網。"""

import asyncio
import json
import sqlite3
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from app import config, db
from app.models import DraftUpdate, ExportRequest
from app.seed import seed
from app.services import draft, qa
from app.services.errors import ConflictError
from app.services.retriever import NgramBM25Retriever
from mcp_server.server import server

_MARKER = "標記字串甲"


@pytest.fixture
def conn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sqlite3.Connection]:
    """暫存資料庫與字面檢索。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "mcp.db")
    monkeypatch.setattr(
        qa.RerankingRetriever, "from_connection", NgramBM25Retriever.from_connection
    )
    monkeypatch.setattr(config, "RETRIEVAL_MIN_SCORE", 0.125)
    connection = db.connect()
    db.init_schema(connection)
    seed(connection)
    yield connection
    connection.close()


def _call(name: str, arguments: dict[str, Any]) -> Any:
    """經 in-process 協定呼叫一次工具。"""

    async def run() -> Any:
        async with Client(server) as client:
            return await client.call_tool(name, arguments)

    return asyncio.run(run())


def _telemetry(stderr: str) -> list[dict[str, Any]]:
    """取出 stderr 中的遙測行。"""
    return [json.loads(line) for line in stderr.splitlines() if line.startswith("{")]


def _counts(conn: sqlite3.Connection) -> dict[str, int]:
    """各資料表筆數。"""
    return {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in db.TABLES
    }


@pytest.mark.parametrize(
    ("draft_type", "risk"), [("parent_notice", "high"), ("activity_record", "low")]
)
def test_create_draft_is_pending_review(
    conn: sqlite3.Connection, draft_type: str, risk: str
) -> None:
    """狀態與角色固定、術語已替換、不回傳內文，夾帶的欄位無效。"""
    source, target = conn.execute(
        "SELECT source_term, target_term FROM glossary ORDER BY id"
    ).fetchone()
    forged = {"status": "approved", "created_by_role": "manager", "role": "manager"}

    result = _call(
        "create_draft",
        {
            "data": {
                "draft_type": draft_type,
                "title": "測試草稿",
                "points": [f"{_MARKER}{source}"],
                **forged,
            },
            **forged,
        },
    )

    assert not result.is_error, result
    receipt = result.structured_content
    assert (receipt["status"], receipt["risk_level"]) == ("pending_review", risk)
    assert {"from": source, "to": target, "count": 1} in receipt[
        "glossary_replacements"
    ]
    assert "content" not in receipt
    assert _MARKER not in json.dumps(receipt, ensure_ascii=False)

    row = conn.execute("SELECT * FROM drafts WHERE id = ?", (receipt["id"],)).fetchone()
    assert (row["status"], row["created_by_role"]) == ("pending_review", "mcp_agent")
    assert f"{_MARKER}{target}" in row["content"]
    audit = conn.execute(
        "SELECT action, actor_role FROM audit_log"
        " WHERE entity_type = 'draft' AND entity_id = ? ORDER BY id",
        (receipt["id"],),
    )
    assert [tuple(item) for item in audit] == [
        ("create", "mcp_agent"),
        ("submit", "mcp_agent"),
    ]


def test_created_draft_needs_manager_approval(conn: sqlite3.Connection) -> None:
    """MCP 建立、退回、修改後仍不可自評；送審核准後才可匯出。"""
    result = _call(
        "create_draft",
        {
            "data": {
                "draft_type": "activity_record",
                "title": "放行測試",
                "points": ["要點"],
            }
        },
    )
    assert not result.is_error, result
    draft_id = result.structured_content["id"]
    pending = draft.get_draft(conn, draft_id)
    draft.reject_draft(
        conn,
        draft_id,
        role="manager",
        content_version=pending.content_version,
        note="請補充",
    )
    edited = draft.update_draft(
        conn, draft_id, DraftUpdate(title="放行測試", content="補充"), role="teacher"
    )

    with pytest.raises(ConflictError) as raised:
        draft.confirm_draft(
            conn, draft_id, role="teacher", content_version=edited.content_version
        )
    assert raised.value.code == "DRAFT_REQUIRES_APPROVAL"
    assert draft.get_draft(conn, draft_id) == edited

    draft.submit_draft(conn, draft_id, role="teacher")
    draft.approve_draft(
        conn, draft_id, role="manager", content_version=edited.content_version
    )
    exported = draft.export_draft(
        conn, draft_id, ExportRequest(format="md"), role="teacher"
    )
    assert exported.status == "exported"


def test_read_only_tools_do_not_write(conn: sqlite3.Connection) -> None:
    """三個唯讀工具不改變任何資料表筆數。"""
    before = _counts(conn)

    found = _call("search_knowledge", {"query": "事假一年有幾天？"}).structured_content
    missing = _call("search_knowledge", {"query": "火星探測器燃料"}).structured_content
    chunk_id = found["passages"][0]["chunk_id"]
    citation = _call("get_citation", {"chunk_id": chunk_id}).structured_content
    everything = _call("list_unanswered", {"status": None}).structured_content
    limited = _call("list_unanswered", {"limit": 1}).structured_content

    assert found["found"] is True
    assert (missing["found"], missing["passages"]) == (False, [])
    assert missing["message"]
    assert citation["content"] == found["passages"][0]["content"]
    assert len(everything["items"]) > len(limited["items"]) == 1
    assert _counts(conn) == before


@pytest.mark.parametrize(
    ("name", "arguments", "logged", "code"),
    [
        ("list_unanswered", {}, "list_unanswered", None),
        (
            "search_knowledge",
            {"query": _MARKER, "top_k": 99},
            "search_knowledge",
            "INVALID_ARGUMENTS",
        ),
        (
            "search_knowledge",
            {"query": _MARKER * config.QUERY_MAX_CHARS},
            "search_knowledge",
            "INVALID_ARGUMENTS",
        ),
        ("search_knowledge", {"query": "？！"}, "search_knowledge", "EMPTY_QUERY"),
        ("get_citation", {"chunk_id": 999999}, "get_citation", "CHUNK_NOT_FOUND"),
        (_MARKER, {"query": _MARKER}, "unknown", "UNKNOWN_TOOL"),
    ],
)
def test_telemetry_and_errors(
    conn: sqlite3.Connection,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    name: str,
    arguments: dict[str, Any],
    logged: str,
    code: str | None,
) -> None:
    """每次呼叫一行遙測；錯誤帶代碼，log 不含輸入。"""
    result = _call(name, arguments)

    assert result.is_error is (code is not None)
    if code:
        assert code in result.content[0].text
    stderr = capsys.readouterr().err
    (line,) = _telemetry(stderr)
    assert set(line) == {"tool", "latency_ms", "success"}
    assert (line["tool"], line["success"]) == (logged, code is None)
    assert _MARKER not in stderr + caplog.text


def test_unexpected_error_is_hidden(
    conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """非預期例外只記類別名稱，對外回固定訊息。"""

    def fail(*args: object) -> None:
        raise RuntimeError(_MARKER)

    monkeypatch.setattr(qa, "list_unanswered", fail)

    result = _call("list_unanswered", {})

    assert result.is_error
    assert "INTERNAL_ERROR" in result.content[0].text
    assert _MARKER not in result.content[0].text
    stderr = capsys.readouterr().err
    assert [line["success"] for line in _telemetry(stderr)] == [False]
    assert "RuntimeError" in caplog.text
    assert _MARKER not in stderr + caplog.text


def test_create_draft_waits_for_write_lock(conn: sqlite3.Connection) -> None:
    """另一連線短暫持有寫入鎖時，等待後成功。"""
    holder = db.connect(check_same_thread=False)
    holder.execute("BEGIN IMMEDIATE")
    released = threading.Event()

    def release() -> None:
        released.set()
        holder.commit()

    timer = threading.Timer(1.0, release)
    timer.start()
    try:
        result = _call(
            "create_draft",
            {
                "data": {
                    "draft_type": "activity_record",
                    "title": "鎖定測試",
                    "points": ["要點"],
                }
            },
        )
        assert released.is_set()
    finally:
        timer.join()
        holder.close()

    assert not result.is_error, result


def test_real_stdio_subprocess(tmp_path: Path) -> None:
    """子行程以 stdio 提供服務，遙測寫到 stderr。"""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server"],
        env={"FIELD_COPILOT_DB_PATH": str(tmp_path / "stdio.db")},
        cwd=Path(__file__).resolve().parents[1],
    )

    with (tmp_path / "stderr.log").open("w+", encoding="utf-8") as errlog:

        async def run() -> tuple[list[str], Any]:
            async with Client(stdio_client(params, errlog=errlog)) as client:
                tools = await client.list_tools()
                result = await client.call_tool("list_unanswered", {})
                return [tool.name for tool in tools.tools], result

        names, result = asyncio.run(run())
        errlog.seek(0)
        stderr = errlog.read()

    assert len(names) == 4
    assert not result.is_error and result.structured_content["items"]
    assert [line["tool"] for line in _telemetry(stderr)] == ["list_unanswered"]
