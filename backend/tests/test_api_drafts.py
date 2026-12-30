"""草稿 API 測試。"""

import json
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import db
from app.services import qa
from app.services.errors import UnavailableError

MANAGER = {"X-Demo-Role": "manager"}
STATUSES = (
    "draft",
    "pending_review",
    "approved",
    "rejected",
    "self_confirmed",
    "exported",
)
# 動作 -> {允許的目前狀態: 結果狀態}
ALLOWED = {
    "edit": {"draft": "draft", "rejected": "draft"},
    "submit": {"draft": "pending_review", "rejected": "pending_review"},
    "confirm": {"draft": "self_confirmed"},
    "approve": {"pending_review": "approved"},
    "reject": {"pending_review": "rejected"},
    "export": {s: "exported" for s in ("approved", "self_confirmed", "exported")},
}


def _create(client: TestClient, draft_type: str = "weekly_summary", **fields) -> dict:
    """建立草稿並回傳內容。"""
    body = {"draft_type": draft_type, "title": "遠足通知", "points": ["請小朋友帶水"]}
    response = client.post("/api/drafts", json=body | fields)
    assert response.status_code == 201, response.text
    return response.json()


def _version(client: TestClient, draft_id: int) -> str:
    """目前版本；草稿讀不到時給任意值，讓請求本體仍合格式。"""
    response = client.get(f"/api/drafts/{draft_id}")
    return response.json().get("content_version", "unknown")


def _act(client: TestClient, draft_id: int, action: str, headers=None, **body):
    """執行狀態動作。"""
    if action == "edit":
        payload = {"title": "新標題", "content": "新內文"} | body
        return client.put(f"/api/drafts/{draft_id}", json=payload, headers=headers)
    if action == "export":
        body = {"format": "md"} | body
    elif action == "reject":
        body = {"note": "請補充"} | body
    if action in ("confirm", "approve", "reject"):
        body = {"content_version": _version(client, draft_id)} | body
    return client.post(f"/api/drafts/{draft_id}/{action}", json=body, headers=headers)


def _snapshot(conn: sqlite3.Connection) -> list[list[tuple]]:
    """草稿、稽核與事件的完整內容。"""
    return [
        [tuple(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY id")]
        for table in ("drafts", "audit_log", "events")
    ]


@pytest.mark.parametrize("risk", ["high", "low"])
@pytest.mark.parametrize("status", STATUSES)
@pytest.mark.parametrize("action", ALLOWED)
def test_state_matrix(
    client: TestClient,
    api_conn: sqlite3.Connection,
    action: str,
    status: str,
    risk: str,
) -> None:
    """每個狀態與動作的組合；被拒絕的動作不改任何資料。"""
    draft_type = "parent_notice" if risk == "high" else "weekly_summary"
    draft_id = _create(client, draft_type)["id"]
    with db.transaction(api_conn):
        api_conn.execute(
            "UPDATE drafts SET status = ? WHERE id = ?", (status, draft_id)
        )
    before = _snapshot(api_conn)

    role = "manager" if action in ("approve", "reject") else "admin"
    note = {"approve": "核准備註", "reject": "請補充"}.get(action)
    body = {"note": note} if note else {}
    response = _act(client, draft_id, action, {"X-Demo-Role": role}, **body)

    expected = ALLOWED[action].get(status)
    if action == "confirm" and risk == "high":
        error = "DRAFT_REQUIRES_APPROVAL"
    elif expected:
        assert response.status_code == 200, response.text
        assert response.json()["status"] == expected
        old, new = before[1], _snapshot(api_conn)[1]
        assert new[: len(old)] == old
        added = [
            tuple(row)
            for row in api_conn.execute(
                "SELECT entity_type, entity_id, action, actor_role, note"
                " FROM audit_log ORDER BY id LIMIT -1 OFFSET ?",
                (len(old),),
            )
        ]
        if action == "export" and status == "exported":
            assert added == []
        else:
            name = "self_confirm" if action == "confirm" else action
            assert added == [("draft", draft_id, name, role, note or "")]
        return
    else:
        error = {"edit": "DRAFT_NOT_EDITABLE", "export": "DRAFT_NOT_APPROVED"}.get(
            action, "INVALID_TRANSITION"
        )
    assert response.status_code == 409
    assert response.json()["error_code"] == error
    assert _snapshot(api_conn) == before


def test_create_replaces_terms_but_keeps_quotes_verbatim(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """內文做術語替換，引文與分塊逐字相符。"""
    created = _create(client, "parent_notice", title="代課費與銷假")
    assert created["title"] == "代課鐘點費與銷假"
    assert created["risk_level"] == "high"
    assert created["input_payload"]["title"] == "代課費與銷假"
    assert {"from": "小朋友", "to": "學生", "count": 1} in created[
        "glossary_replacements"
    ]
    assert {"from": "代課費", "to": "代課鐘點費", "count": 1} in created[
        "glossary_replacements"
    ]
    assert [entry["action"] for entry in created["audit_log"]] == ["create"]

    body, references = created["content"].split("\n\n## 參考依據\n\n")
    assert "小朋友" not in body
    lines = references.split("\n")
    assert len(lines) == len(set(lines))
    contents = [row[0] for row in api_conn.execute("SELECT content FROM chunks")]
    for line in lines:
        quote, section = re.fullmatch(r"- 「(.*)」（出處：(.*)）", line).groups()
        assert any(quote in content for content in contents)
        assert api_conn.execute(
            "SELECT 1 FROM chunks WHERE section_path = ? AND instr(content, ?) > 0",
            (section, quote),
        ).fetchone()
    # 此標題會引用含術語來源詞的章節名稱，章節名稱不得被替換。
    assert "代課費與銷假" in references
    ids = [source["id"] for source in created["source_documents"]]
    assert ids and len(ids) == len(set(ids))


def test_create_without_references(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """沒有引文時省略整節。"""

    class Empty:
        def search(self, query: str, top_k: int = 3) -> list:
            return []

    monkeypatch.setattr(qa.RerankingRetriever, "from_connection", lambda conn: Empty())
    created = _create(client)
    assert "參考依據" not in created["content"]
    assert created["source_documents"] == []


def test_create_model_unavailable(
    client: TestClient,
    api_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """模型無法使用時回 503，不留下草稿與稽核。"""

    class Broken:
        def search(self, query: str, top_k: int = 3) -> list:
            raise UnavailableError("MODEL_UNAVAILABLE", "模型暫時無法使用。")

    monkeypatch.setattr(qa.RerankingRetriever, "from_connection", lambda conn: Broken())
    before = _snapshot(api_conn)
    response = client.post(
        "/api/drafts",
        json={"draft_type": "weekly_summary", "title": "標題", "points": ["要點"]},
    )
    assert response.status_code == 503
    assert response.json()["error_code"] == "MODEL_UNAVAILABLE"
    assert _snapshot(api_conn) == before


@pytest.mark.parametrize(
    ("action", "role"),
    [
        ("approve", "teacher"),
        ("approve", "admin"),
        ("reject", "teacher"),
        ("reject", "admin"),
    ],
)
def test_review_forbidden(
    client: TestClient, api_conn: sqlite3.Connection, action: str, role: str
) -> None:
    """非主管核准或退回一律 403，且角色檢查先於 404。"""
    draft_id = _create(client)["id"]
    _act(client, draft_id, "submit")
    before = _snapshot(api_conn)
    for target in (draft_id, 999999):
        response = _act(client, target, action, {"X-Demo-Role": role})
        assert response.status_code == 403
        assert response.json()["error_code"] == "FORBIDDEN"
    assert _snapshot(api_conn) == before


def test_reject_note_and_audit_order(client: TestClient) -> None:
    """退回備註必填；稽核依時間順序。"""
    draft_id = _create(client, "parent_notice")["id"]
    _act(client, draft_id, "submit")
    blank = _act(client, draft_id, "reject", MANAGER, note="  ")
    assert blank.status_code == 400
    assert blank.json()["error_code"] == "REJECT_NOTE_REQUIRED"
    _act(client, draft_id, "reject", MANAGER, note="請補時間")
    _act(client, draft_id, "edit")
    _act(client, draft_id, "submit")
    approved = _act(client, draft_id, "approve", MANAGER).json()
    assert approved["status"] == "approved"
    log = client.get(f"/api/drafts/{draft_id}").json()["audit_log"]
    assert [(e["action"], e["actor_role"]) for e in log] == [
        ("create", "teacher"),
        ("submit", "teacher"),
        ("reject", "manager"),
        ("edit", "teacher"),
        ("submit", "teacher"),
        ("approve", "manager"),
    ]
    assert log[2]["note"] == "請補時間"


def test_repeat_export_counts_once(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """重複匯出只寫一次稽核、只計一次省時，但每次都有事件。"""
    draft_id = _create(client)["id"]
    _act(client, draft_id, "confirm")
    first = _act(client, draft_id, "export", saved_minutes=30).json()
    second = _act(client, draft_id, "export", format="line").json()
    assert first["filename"] == "校外教學通知.md"
    assert second["filename"] is None and not second["content"].startswith("#")
    events = [
        json.loads(row[0])
        for row in api_conn.execute(
            "SELECT payload_json FROM events WHERE event_type = 'draft_exported'"
            " AND is_seed = 0 ORDER BY id"
        )
    ]
    assert events == [
        {"draft_id": draft_id, "format": "md", "saved_minutes": 30},
        {"draft_id": draft_id, "format": "line"},
    ]
    log = client.get(f"/api/drafts/{draft_id}").json()["audit_log"]
    assert [e["action"] for e in log].count("export") == 1


@pytest.mark.parametrize(
    ("title", "filename"),
    [('a/b\\c:d*e?f"g<h>i|j\tk', "abcdefghijk.md"), ("/?*", "draft-{id}.md")],
)
def test_export_filename(client: TestClient, title: str, filename: str) -> None:
    """檔名移除不可用字元，清空時改用編號。"""
    draft_id = _create(client)["id"]
    _act(client, draft_id, "edit", title=title)
    _act(client, draft_id, "confirm")
    exported = _act(client, draft_id, "export").json()
    assert exported["filename"] == filename.format(id=draft_id)


def test_list_filter_and_order(client: TestClient) -> None:
    """列表依更新時間與 id 遞減，可依狀態篩選。"""
    first = _create(client)["id"]
    second = _create(client)["id"]
    rows = client.get("/api/drafts").json()
    keys = [(row["updated_at"], row["id"]) for row in rows]
    assert keys == sorted(keys, reverse=True)
    assert {first, second} <= {row["id"] for row in rows}
    assert "content" not in rows[0]
    pending = client.get("/api/drafts", params={"status": "pending_review"}).json()
    assert pending and {row["status"] for row in pending} == {"pending_review"}
    assert client.get("/api/drafts", params={"status": "x"}).status_code == 422


@pytest.mark.parametrize("action", ALLOWED)
def test_missing_and_out_of_range_id(client: TestClient, action: str) -> None:
    """不存在的草稿回 404，超出整數範圍回 422。"""
    missing = _act(client, 999999, action, MANAGER)
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "DRAFT_NOT_FOUND"
    assert _act(client, 2**63, action, MANAGER).status_code == 422
    assert client.get("/api/drafts/999999").status_code == 404
    assert client.get(f"/api/drafts/{2**63}").status_code == 422


@pytest.mark.parametrize(
    ("action", "draft_type"),
    [
        ("approve", "parent_notice"),
        ("reject", "parent_notice"),
        ("confirm", "weekly_summary"),
    ],
)
@pytest.mark.parametrize("changed", [{"title": "新標題"}, {"content": "新內文"}])
def test_stale_version_is_refused(
    client: TestClient,
    api_conn: sqlite3.Connection,
    action: str,
    draft_type: str,
    changed: dict[str, str],
) -> None:
    """標題或內文改過後，舊版本不能放行或退回，資料不變。"""
    created = _create(client, draft_type)
    draft_id, old = created["id"], created["content_version"]
    edit = {"title": created["title"], "content": created["content"]} | changed
    edited = client.put(f"/api/drafts/{draft_id}", json=edit).json()
    assert edited["content_version"] != old
    if action != "confirm":
        _act(client, draft_id, "submit")
    before = _snapshot(api_conn)

    response = _act(client, draft_id, action, MANAGER, content_version=old)

    assert response.status_code == 409
    assert response.json()["error_code"] == "DRAFT_CHANGED"
    assert _snapshot(api_conn) == before
    current = _act(client, draft_id, action, MANAGER)
    assert current.status_code == 200, current.text


@pytest.mark.parametrize(
    ("action", "draft_type"),
    [
        ("approve", "parent_notice"),
        ("reject", "parent_notice"),
        ("confirm", "weekly_summary"),
    ],
)
@pytest.mark.parametrize("body", [None, {}, {"note": "請補充"}])
def test_release_requires_version(
    client: TestClient,
    api_conn: sqlite3.Connection,
    action: str,
    draft_type: str,
    body: dict[str, str] | None,
) -> None:
    """沒有本體或缺少版本回 422，資料不變。"""
    draft_id = _create(client, draft_type)["id"]
    if action != "confirm":
        _act(client, draft_id, "submit")
    before = _snapshot(api_conn)

    url = f"/api/drafts/{draft_id}/{action}"
    response = client.post(url, json=body, headers=MANAGER)

    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_ERROR"
    assert _snapshot(api_conn) == before


def test_version_is_checked_before_reject_note(client: TestClient) -> None:
    """版本過期且備註空白時，先回報版本不符。"""
    draft_id = _create(client)["id"]
    _act(client, draft_id, "submit")
    response = _act(
        client, draft_id, "reject", MANAGER, note="", content_version="stale"
    )
    assert response.json()["error_code"] == "DRAFT_CHANGED"


def test_version_separates_title_from_content(client: TestClient) -> None:
    """標題與內文串接結果相同時，版本仍不同。"""
    draft_id = _create(client)["id"]
    first = _act(client, draft_id, "edit", title="甲乙", content="丙").json()
    second = _act(client, draft_id, "edit", title="甲", content="乙丙").json()
    assert first["content_version"] != second["content_version"]


@pytest.mark.parametrize("status", STATUSES)
def test_confirm_agent_draft_requires_approval(
    client: TestClient, api_conn: sqlite3.Connection, status: str
) -> None:
    """MCP 代理建立的低風險草稿，任何狀態與角色自評都回 409。"""
    draft_id = _create(client)["id"]
    with db.transaction(api_conn):
        api_conn.execute(
            "UPDATE drafts SET status = ?, created_by_role = 'mcp_agent'"
            " WHERE id = ?",
            (status, draft_id),
        )
    before = _snapshot(api_conn)

    for role in ("teacher", "admin", "manager"):
        for body in ({}, {"content_version": "stale"}):
            response = _act(
                client, draft_id, "confirm", {"X-Demo-Role": role}, **body
            )
            assert response.status_code == 409
            assert response.json()["error_code"] == "DRAFT_REQUIRES_APPROVAL"
    assert _snapshot(api_conn) == before


@pytest.mark.parametrize("status", ["self_confirmed", "exported"])
def test_export_unapproved_agent_draft_is_refused(
    client: TestClient, api_conn: sqlite3.Connection, status: str
) -> None:
    """舊資料中未經主管核准的 MCP 草稿，匯出回 409 且資料不變。"""
    draft_id = _create(client)["id"]
    with db.transaction(api_conn):
        api_conn.execute(
            "UPDATE drafts SET status = ?, created_by_role = 'mcp_agent'"
            " WHERE id = ?",
            (status, draft_id),
        )
    before = _snapshot(api_conn)

    response = _act(client, draft_id, "export", MANAGER)

    assert response.status_code == 409
    assert response.json()["error_code"] == "DRAFT_NOT_APPROVED"
    assert _snapshot(api_conn) == before


@pytest.mark.parametrize("draft_type", ["parent_notice", "weekly_summary"])
def test_export_omits_references_for_parent_notice(
    client: TestClient, draft_type: str
) -> None:
    """家長通知的兩種匯出都不含參考依據；儲存的內容與版本不變。"""
    created = _create(client, draft_type)
    draft_id = created["id"]
    assert "## 參考依據" in created["content"]
    if draft_type == "parent_notice":
        _act(client, draft_id, "submit")
        released = _act(client, draft_id, "approve", headers=MANAGER).json()
    else:
        released = _act(client, draft_id, "confirm").json()

    markdown = _act(client, draft_id, "export").json()["content"]
    line = _act(client, draft_id, "export", format="line").json()["content"]

    kept = draft_type == "weekly_summary"
    for text in (markdown, line):
        assert ("參考依據" in text, "出處" in text) == (kept, kept)
        assert "請小朋友帶水" in text or "請學生帶水" in text
    if not kept:
        assert markdown == created["content"].split("\n\n## 參考依據")[0]
    stored = client.get(f"/api/drafts/{draft_id}").json()
    assert stored["content"] == created["content"]
    assert stored["content_version"] == released["content_version"]


def test_export_seed_draft_stays_out_of_real_metrics(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """匯出合成草稿的事件仍屬合成資料。"""
    draft_id = _create(client)["id"]
    _act(client, draft_id, "confirm")
    with db.transaction(api_conn):
        api_conn.execute("UPDATE drafts SET is_seed = 1 WHERE id = ?", (draft_id,))

    def saved(query: str = "") -> int:
        return client.get(f"/api/metrics{query}").json()["saved_minutes"]

    before = saved()
    assert _act(client, draft_id, "export", saved_minutes=30).status_code == 200

    assert saved() == before + 30
    assert saved("?include_seed=false") == 0
    row = api_conn.execute(
        "SELECT is_seed FROM events ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert row["is_seed"] == 1


@pytest.mark.parametrize(
    "document",
    [
        "## 1）熱氣球體驗（校內）\n\n熱氣球體驗需要注意哪些規定：內部代碼甲。",
        "## 熱氣球體驗\n\n熱氣球體驗需要注意哪些規定：甲\u2028內部代碼甲。",
        "## 熱氣球體驗\n\n熱氣球體驗需要注意哪些規定如下：\n"
        "- 依「公文」（出處：總務處）\n- 內部代碼甲。",
    ],
    ids=["heading-parens", "line-separator", "source-like-line"],
)
def test_export_omits_uploaded_references(client: TestClient, document: str) -> None:
    """實際上傳的文件被引用後，家長通知匯出不含任何引文內容。"""
    uploaded = client.post(
        "/api/documents/upload",
        files={"file": ("熱氣球守則.md", document.encode())},
        headers={"X-Demo-Role": "admin"},
    )
    assert uploaded.status_code == 201, uploaded.text
    created = _create(client, "parent_notice", title="熱氣球體驗")
    body, references = created["content"].split("\n\n## 參考依據\n\n")
    assert "內部代碼甲" in references
    draft_id = created["id"]
    _act(client, draft_id, "submit")
    _act(client, draft_id, "approve", headers=MANAGER)

    markdown = _act(client, draft_id, "export").json()["content"]
    line = _act(client, draft_id, "export", format="line").json()["content"]

    assert markdown == body
    assert "內部代碼" not in line and "出處" not in line


def test_export_with_only_references_is_refused(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """移除參考依據後沒有內容時回 409 EXPORT_EMPTY，資料不變。"""
    created = _create(client, "parent_notice")
    path = api_conn.execute("SELECT section_path FROM chunks LIMIT 1").fetchone()[0]
    content = f"## 參考依據\n\n- 「內部條文」（出處：{path}）"
    assert _act(client, created["id"], "edit", content=content).status_code == 200
    assert _act(client, created["id"], "submit").status_code == 200
    assert _act(client, created["id"], "approve", MANAGER).status_code == 200
    before = _snapshot(api_conn)

    response = _act(client, created["id"], "export")

    assert response.status_code == 409
    assert response.json()["error_code"] == "EXPORT_EMPTY"
    assert _snapshot(api_conn) == before
