"""知識庫文件 API 測試。"""

import asyncio
import json
import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import BodyLimitMiddleware
from app.services import kb

ADMIN = {"X-Demo-Role": "admin"}
TODAY = date(2026, 6, 30)


@pytest.fixture(autouse=True)
def _fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    """固定 kb 的今天，避免跨日造成邊界誤差。"""
    monkeypatch.setattr(kb, "_today", lambda: TODAY)


def _upload(client: TestClient, name: str, data: bytes, **form: str):
    """以行政人員身分上傳檔案。"""
    return client.post(
        "/api/documents/upload", files={"file": (name, data)}, data=form, headers=ADMIN
    )


def _paste(client: TestClient, title: str = "貼上文件", content: str = "內容。", **extra):
    """以行政人員身分貼上文字。"""
    body = {"title": title, "content": content, **extra}
    return client.post("/api/documents/paste", json=body, headers=ADMIN)


def _set_status(client: TestClient, document_id: int, status: str):
    """以行政人員身分變更文件狀態。"""
    return client.patch(
        f"/api/documents/{document_id}/status",
        json={"status": status},
        headers=ADMIN,
    )


def _outcome(response) -> tuple[int, str]:
    """回傳（狀態碼, 錯誤代碼）。"""
    return response.status_code, response.json()["error_code"]


def _counts(conn: sqlite3.Connection) -> list[int]:
    """文件、分塊與稽核紀錄的筆數。"""
    return [
        conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("documents", "chunks", "audit_log")
    ]


def _chunk_total(conn: sqlite3.Connection) -> int:
    """未封存文件的分塊總數。"""
    return conn.execute(
        "SELECT COUNT(*) FROM chunks c JOIN documents d ON d.id = c.document_id"
        " WHERE d.status != 'archived'"
    ).fetchone()[0]


def test_list_and_detail(client: TestClient) -> None:
    """所有角色可讀；列表依 id 且不含內文。"""
    documents = client.get("/api/documents").json()

    assert [d["id"] for d in documents] == sorted(d["id"] for d in documents)
    assert documents and "content" not in documents[0]
    detail = client.get(f"/api/documents/{documents[0]['id']}").json()
    assert detail["content"]
    assert {k: v for k, v in detail.items() if k != "content"} == documents[0]


@pytest.mark.parametrize(
    ("document_id", "expected"),
    [
        ("9999", (404, "DOCUMENT_NOT_FOUND")),
        (str(2**63 - 1), (404, "DOCUMENT_NOT_FOUND")),
        ("0", (422, "VALIDATION_ERROR")),
        ("-1", (422, "VALIDATION_ERROR")),
        (str(2**63), (422, "VALIDATION_ERROR")),
        ("9" * 4301, (422, "VALIDATION_ERROR")),
        ("-" + "9" * 5000, (422, "VALIDATION_ERROR")),
    ],
)
def test_document_id_range(
    client: TestClient, document_id: str, expected: tuple[int, str]
) -> None:
    """查詢與改狀態的 id 範圍檢查。"""
    assert _outcome(client.get(f"/api/documents/{document_id}")) == expected
    assert _outcome(_set_status(client, document_id, "active")) == expected


@pytest.mark.parametrize("headers", [{}, {"X-Demo-Role": "teacher"}])
def test_teacher_cannot_write(
    client: TestClient, api_conn: sqlite3.Connection, headers: dict[str, str]
) -> None:
    """教師不得上傳、貼上或改狀態。"""
    before = _counts(api_conn)
    responses = [
        client.post(
            "/api/documents/upload", files={"file": ("a.md", b"x")}, headers=headers
        ),
        client.post(
            "/api/documents/paste",
            json={"title": "甲", "content": "內容"},
            headers=headers,
        ),
        client.patch(
            "/api/documents/1/status", json={"status": "archived"}, headers=headers
        ),
    ]

    assert [_outcome(r) for r in responses] == [(403, "FORBIDDEN")] * 3
    assert _counts(api_conn) == before


def test_upload_defaults_and_normalization(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """移除 BOM、統一換行、標題取檔名，選填欄位套用預設並寫稽核。"""
    data = "\ufeff## 甲\r\n\r\n第一行\r第二行".encode()

    response = client.post(
        "/api/documents/upload",
        files={"file": ("資料夾\\公告（一）　 草案.MD", data)},
        data={"category": "  "},
        headers={"X-Demo-Role": "manager"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "公告（一） 草案"
    assert (
        body["category"],
        body["owner_role"],
        body["doc_version"],
        body["published_date"],
        body["status"],
        body["is_seed"],
    ) == ("未分類", "未指定", "1.0", TODAY.isoformat(), "active", False)
    detail = client.get(f"/api/documents/{body['id']}").json()
    assert detail["content"] == "## 甲\n\n第一行\n第二行"
    chunk = api_conn.execute(
        "SELECT section_path, content FROM chunks WHERE document_id = ?", (body["id"],)
    ).fetchone()
    assert tuple(chunk) == ("公告（一） 草案 > 甲", "第一行\n第二行")
    audit = api_conn.execute(
        "SELECT action, actor_role FROM audit_log"
        " WHERE entity_type = 'document' AND entity_id = ?",
        (body["id"],),
    ).fetchall()
    assert [tuple(row) for row in audit] == [("create", "manager")]


def test_upload_form_fields(client: TestClient) -> None:
    """表單欄位覆寫預設值；.txt 不解析 Markdown 標題。"""
    response = _upload(
        client,
        "a.txt",
        "# 不是標題".encode(),
        title="自訂標題",
        category="行政",
        owner_role="教學組",
        doc_version="2.1",
        published_date="2026-01-02",
    )

    assert response.status_code == 201
    body = response.json()
    assert [
        body[key]
        for key in ("title", "category", "owner_role", "doc_version", "published_date")
    ] == ["自訂標題", "行政", "教學組", "2.1", "2026-01-02"]


@pytest.mark.parametrize("field", ["category", "owner_role", "doc_version"])
def test_optional_field_length(client: TestClient, field: str) -> None:
    """上傳與貼上的選填欄位限 100 字。"""
    for response in (
        _upload(client, "a.md", b"x", **{field: "字" * 101}),
        _paste(client, **{field: "字" * 101}),
    ):
        assert _outcome(response) == (422, "VALIDATION_ERROR")
    assert _upload(client, "a.md", b"x", **{field: "字" * 100}).status_code == 201


@pytest.mark.parametrize(
    ("name", "data", "status", "code"),
    [
        ("a.pdf", b"\xff", 400, "UNSUPPORTED_FILE_TYPE"),
        ("a", b"x", 400, "UNSUPPORTED_FILE_TYPE"),
        ("a.txt", b"\xff" * 1_048_577, 413, "CONTENT_TOO_LARGE"),
        ("a.txt", b"\xff\xfe\x00", 400, "INVALID_ENCODING"),
        ("a.txt", b"a\x00b", 400, "BINARY_CONTENT"),
        ("a.txt", b"a\x7fb", 400, "BINARY_CONTENT"),
        ("a.txt", b"", 400, "EMPTY_CONTENT"),
        ("a.txt", b" \t\r\n", 400, "EMPTY_CONTENT"),
        ("a.md", "# 只有標題".encode(), 400, "EMPTY_CONTENT"),
        (".md", b"x", 400, "INVALID_TITLE"),
        ("字" * 201 + ".md", b"x", 400, "INVALID_TITLE"),
    ],
)
def test_upload_rejections(
    client: TestClient,
    api_conn: sqlite3.Connection,
    name: str,
    data: bytes,
    status: int,
    code: str,
) -> None:
    """依序檢查；失敗不留下文件、分塊或稽核紀錄。"""
    before = _counts(api_conn)

    assert _outcome(_upload(client, name, data)) == (status, code)
    assert _counts(api_conn) == before


def test_size_limit_is_inclusive(client: TestClient) -> None:
    """剛好 UPLOAD_MAX_BYTES 可入庫（空白填充不增加分塊）。"""
    data = b"a" + b" " * (config.UPLOAD_MAX_BYTES - 1)

    assert _upload(client, "滿.txt", data).status_code == 201
    assert _paste(client, content=data.decode()).status_code == 201
    over = data.decode() + " "
    assert _outcome(_paste(client, "超過", over)) == (413, "CONTENT_TOO_LARGE")
    # 以 UTF-8 位元組計，不是字數
    wide = "字" * (config.UPLOAD_MAX_BYTES // 3 + 1)
    assert _outcome(_paste(client, "超過", wide)) == (413, "CONTENT_TOO_LARGE")


@pytest.mark.parametrize(
    ("title", "content", "code"),
    [
        ("甲", "", "EMPTY_CONTENT"),
        ("甲", " \n ", "EMPTY_CONTENT"),
        ("甲", "a\x1bb", "BINARY_CONTENT"),
        (" ", "內容", "INVALID_TITLE"),
        ("甲\x00", "內容", "INVALID_TITLE"),
        ("甲\x1c乙", "內容", "INVALID_TITLE"),
        ("字" * 201, "內容", "INVALID_TITLE"),
        (" ", "", "EMPTY_CONTENT"),
    ],
)
def test_paste_rejections(
    client: TestClient,
    api_conn: sqlite3.Connection,
    title: str,
    content: str,
    code: str,
) -> None:
    """貼上的錯誤回 400，且不寫入任何資料。"""
    before = _counts(api_conn)

    assert _outcome(_paste(client, title, content)) == (400, code)
    assert _counts(api_conn) == before


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (rb'{"title": "x", "content": "a\ud800"}', "BINARY_CONTENT"),
        (rb'{"title": "x\ud800", "content": "a"}', "INVALID_TITLE"),
    ],
)
def test_paste_lone_surrogate(client: TestClient, body: bytes, code: str) -> None:
    """無法以 UTF-8 儲存的代理字元回 400，不是 500。"""
    response = client.post(
        "/api/documents/paste",
        content=body,
        headers={**ADMIN, "Content-Type": "application/json"},
    )

    assert _outcome(response) == (400, code)


def test_duplicate_title_including_archived(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """同名（正規化後、含已封存）回 409。"""
    document_id = _paste(client, "甲 乙", "內容").json()["id"]
    assert _set_status(client, document_id, "archived").status_code == 200
    before = _counts(api_conn)

    for response in (
        _paste(client, "  甲\t\n乙 ", "其他"),
        _upload(client, "甲 乙.md", b"other"),
    ):
        assert _outcome(response) == (409, "DOCUMENT_TITLE_EXISTS")
    assert _counts(api_conn) == before


def test_integrity_error_becomes_conflict(
    client: TestClient,
    api_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """入庫時的 UNIQUE 衝突轉成同一個 409。"""

    def fail(*args: object, **kwargs: object) -> int:
        """模擬 UNIQUE 衝突。"""
        raise sqlite3.IntegrityError("UNIQUE constraint failed: documents.title")

    monkeypatch.setattr(kb, "insert_document", fail)
    before = _counts(api_conn)

    assert _outcome(_paste(client)) == (409, "DOCUMENT_TITLE_EXISTS")
    assert _counts(api_conn) == before


def test_html_is_stored_verbatim(client: TestClient) -> None:
    """含 <script> 的內容原樣存為純文字。"""
    content = "<script>alert(1)</script> & <b>粗</b>"

    document_id = _paste(client, content=content).json()["id"]

    assert client.get(f"/api/documents/{document_id}").json()["content"] == content


def test_chunks_per_document_limit(
    client: TestClient,
    api_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """單一文件分塊數剛好上限可入庫，超過回 413。"""
    monkeypatch.setattr(config, "MAX_CHUNKS_PER_DOCUMENT", 3)
    before = _counts(api_conn)

    assert _outcome(_paste(client, content="a\n\n" * 4)) == (413, "TOO_MANY_CHUNKS")
    assert _counts(api_conn) == before
    assert _paste(client, content="a\n\n" * 3).status_code == 201


def test_knowledge_base_total_limit(
    client: TestClient,
    api_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """未封存分塊總數有上限，入庫與解除封存都檢查。"""
    monkeypatch.setattr(config, "RERANK_CANDIDATES", _chunk_total(api_conn) + 2)
    first = _paste(client, "一", "a\n\nb").json()["id"]
    before = _counts(api_conn)
    assert _outcome(_paste(client, "二", "c")) == (409, "KNOWLEDGE_BASE_FULL")
    assert _counts(api_conn) == before

    # 未封存狀態之間切換不受上限影響
    assert _set_status(client, first, "needs_update").status_code == 200
    assert _set_status(client, first, "archived").status_code == 200
    assert _paste(client, "二", "c").status_code == 201
    before = _counts(api_conn)
    assert _outcome(_set_status(client, first, "active")) == (
        409,
        "KNOWLEDGE_BASE_FULL",
    )
    assert _counts(api_conn) == before
    assert client.get(f"/api/documents/{first}").json()["status"] == "archived"


@pytest.mark.parametrize(("age", "expected"), [(180, False), (181, True)])
def test_stale_boundary(client: TestClient, age: int, expected: bool) -> None:
    """超過 180 天才待更新；封存後一律 False。"""
    published = (TODAY - timedelta(days=age)).isoformat()
    body = _paste(client, published_date=published).json()

    assert body["needs_update"] is expected
    assert _set_status(client, body["id"], "needs_update").json()["needs_update"]
    archived = _set_status(client, body["id"], "archived").json()
    assert archived["needs_update"] is False


def test_status_change_audit(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """改變狀態寫稽核；狀態相同不寫稽核也不改 updated_at。"""
    document_id = _paste(client).json()["id"]
    api_conn.execute(
        "UPDATE documents SET updated_at = '2000-01-01T00:00:00Z' WHERE id = ?",
        (document_id,),
    )
    api_conn.commit()

    same = _set_status(client, document_id, "active")
    assert same.status_code == 200
    assert same.json()["updated_at"] == "2000-01-01T00:00:00Z"

    changed = _set_status(client, document_id, "needs_update").json()
    assert changed["updated_at"] != "2000-01-01T00:00:00Z"
    rows = api_conn.execute(
        "SELECT action, actor_role, note FROM audit_log"
        " WHERE entity_type = 'document' AND entity_id = ? ORDER BY id",
        (document_id,),
    ).fetchall()
    assert [tuple(row) for row in rows] == [
        ("create", "admin", ""),
        ("set_status", "admin", "active -> needs_update"),
    ]


@pytest.mark.parametrize("field", ["category", "owner_role", "doc_version"])
@pytest.mark.parametrize("value", ["a\x00b", "a\nb", "a\x7f"])
def test_optional_field_control_chars(
    client: TestClient, api_conn: sqlite3.Connection, field: str, value: str
) -> None:
    """選填欄位含控制字元回 400，不寫入任何資料。"""
    before = _counts(api_conn)

    for response in (
        _upload(client, "a.md", b"x", **{field: value}),
        _paste(client, **{field: value}),
    ):
        assert _outcome(response) == (400, "INVALID_FIELD")
    assert _counts(api_conn) == before


def test_huge_heading_is_rejected_without_amplification(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """超長 H1 加大量章節：計數不帶原始標題、到上限即停。"""
    titles: list[str] = []
    produced: list[kb.ChunkDraft] = []
    original = kb._iter_chunks

    def spy(title: str, content: str, *, is_markdown: bool):
        """記錄傳入的標題與實際產出的分塊。"""
        titles.append(title)
        for chunk in original(title, content, is_markdown=is_markdown):
            produced.append(chunk)
            yield chunk

    monkeypatch.setattr(kb, "_iter_chunks", spy)
    data = ("# " + "長" * 40_000 + "\n" + "## 節\n內\n" * 2000).encode()

    assert _outcome(_upload(client, "a.md", data)) == (413, "TOO_MANY_CHUNKS")
    assert titles == [""]
    assert len(produced) == config.MAX_CHUNKS_PER_DOCUMENT + 1
    assert max(len(chunk.section_path) for chunk in produced) < 500


def test_audit_failure_rolls_back(
    client: TestClient,
    api_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """稽核寫入失敗時，文件與分塊一併回滾。"""

    def fail(*args: object, **kwargs: object) -> None:
        """模擬稽核寫入失敗。"""
        raise RuntimeError("稽核失敗")

    monkeypatch.setattr(db, "write_audit", fail)
    before = _counts(api_conn)

    with pytest.raises(RuntimeError):
        kb.paste_document(api_conn, title="甲", content="內容", actor_role="admin")

    assert not api_conn.in_transaction
    assert _counts(api_conn) == before


@pytest.mark.parametrize("chunked", [False, True])
def test_request_body_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, chunked: bool
) -> None:
    """請求本體超過上限的 3 倍加 64 KiB 回 413，有無 Content-Length 都一樣。"""
    monkeypatch.setattr(config, "UPLOAD_MAX_BYTES", 100)
    data = b"x" * (300 + 65_536 + 1)

    response = client.post(
        "/api/documents/paste",
        content=iter([data]) if chunked else data,
        headers={**ADMIN, "Content-Type": "application/json"},
    )

    assert ("content-length" in response.request.headers) is not chunked
    assert _outcome(response) == (413, "CONTENT_TOO_LARGE")


@pytest.mark.parametrize(("last", "passed"), [(100, True), (101, False)])
def test_body_limit_counts_all_messages(
    monkeypatch: pytest.MonkeyPatch, last: int, passed: bool
) -> None:
    """分段到達的本體累計計算；未超過時原樣交給下一層。"""
    monkeypatch.setattr(config, "UPLOAD_MAX_BYTES", 100)
    incoming = [
        {"type": "http.request", "body": b"a" * (200 + 65_536), "more_body": True},
        {"type": "http.request", "body": b"b" * last, "more_body": False},
    ]
    received: list[dict] = []
    sent: list[dict] = []

    async def inner(scope, receive, send) -> None:
        """讀完本體。"""
        received.extend([await receive(), await receive()])

    async def run() -> None:
        """以兩段訊息呼叫 middleware。"""
        pending = iter(list(incoming))

        async def receive() -> dict:
            """依序回傳訊息。"""
            return next(pending)

        async def send(message: dict) -> None:
            """收集回應。"""
            sent.append(message)

        scope = {"type": "http", "path": "/api/x", "headers": []}
        await BodyLimitMiddleware(inner)(scope, receive, send)

    asyncio.run(run())

    assert received == (incoming if passed else [])
    assert [m.get("status") for m in sent[:1]] == ([] if passed else [413])


def test_escaped_paste_at_size_limit(client: TestClient) -> None:
    """剛好 UPLOAD_MAX_BYTES 的中文內容以 \\uXXXX 跳脫送出仍可入庫。"""
    # 全形空白同樣佔 3 位元組，去頭尾後只剩一個分塊
    content = "字a" + "\u3000" * ((config.UPLOAD_MAX_BYTES - 4) // 3)
    assert len(content.encode()) == config.UPLOAD_MAX_BYTES
    body = json.dumps({"title": "跳脫", "content": content}).encode()
    assert len(body) > config.UPLOAD_MAX_BYTES * 2

    response = client.post(
        "/api/documents/paste",
        content=body,
        headers={**ADMIN, "Content-Type": "application/json"},
    )

    assert response.status_code == 201
