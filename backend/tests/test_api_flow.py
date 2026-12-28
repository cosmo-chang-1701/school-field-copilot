"""API 全流程測試（不使用 LLM），操作一律透過 HTTP。"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.models import DraftCreate
from app.services import draft, qa, reranker

# 在 client fixture 換成字面檢索替身之前，先保留真正的建構方法。
_REAL_FROM_CONNECTION = qa.RerankingRetriever.__dict__["from_connection"]

ADMIN = {"X-Demo-Role": "admin"}
MANAGER = {"X-Demo-Role": "manager"}
ANSWERABLE = "事假要提前幾天申請？"
UNANSWERABLE = "火星基地的氧氣存量"


def _metrics(client: TestClient) -> dict:
    """不含種子資料的看板指標。"""
    response = client.get("/api/metrics", params={"include_seed": "false"})
    assert response.status_code == 200, response.text
    body = response.json()
    del body["include_seed"], body["generated_at"]
    return body


def test_full_flow_updates_metrics(client: TestClient) -> None:
    """提問、回饋、補文件結案、草稿核准匯出後，看板與稽核紀錄相符。"""
    assert _metrics(client) == {
        "questions_last_7_days": 0,
        "cited_answer_rate": None,
        "refusal_rate": None,
        "draft_approval_rate": None,
        "open_unanswered": 0,
        "saved_minutes": 0,
    }

    answered = client.post("/api/questions", json={"query": ANSWERABLE})
    assert answered.status_code == 200, answered.text
    assert not answered.json()["refused"] and answered.json()["citations"]
    feedback = client.post(
        f"/api/questions/{answered.json()['question_id']}/feedback",
        json={"rating": "helpful"},
    )
    assert feedback.status_code == 201, feedback.text

    refused = client.post("/api/questions", json={"query": UNANSWERABLE})
    assert refused.status_code == 200, refused.text
    assert refused.json()["refused"] and not refused.json()["citations"]
    [unanswered] = [
        item
        for item in client.get("/api/unanswered", params={"status": "open"}).json()
        if item["query"] == UNANSWERABLE
    ]
    assert unanswered["question_id"] == refused.json()["question_id"]

    document = client.post(
        "/api/documents/paste",
        json={"title": "火星基地維生手冊", "content": "氧氣存量每週盤點一次。"},
        headers=ADMIN,
    )
    assert document.status_code == 201, document.text
    closed = client.patch(
        f"/api/unanswered/{unanswered['id']}",
        json={"status": "resolved", "linked_document_id": document.json()["id"]},
        headers=ADMIN,
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "resolved"
    assert closed.json()["linked_document_title"] == "火星基地維生手冊"

    created = client.post(
        "/api/drafts",
        json={
            "draft_type": "parent_notice",
            "title": "校外教學通知",
            "points": ["請學生攜帶飲用水"],
        },
    )
    assert created.status_code == 201, created.text
    draft_url = f"/api/drafts/{created.json()['id']}"

    early = client.post(f"{draft_url}/export", json={"format": "md"})
    assert early.status_code == 409
    assert early.json()["error_code"] == "DRAFT_NOT_APPROVED"
    assert client.post(f"{draft_url}/submit").status_code == 200
    release = {"content_version": created.json()["content_version"]}
    own = client.post(f"{draft_url}/approve", json=release)
    assert own.status_code == 403
    assert own.json()["error_code"] == "FORBIDDEN"
    approved = client.post(f"{draft_url}/approve", json=release, headers=MANAGER)
    assert approved.status_code == 200, approved.text

    line = client.post(f"{draft_url}/export", json={"format": "line"})
    assert line.status_code == 200, line.text
    assert line.json()["filename"] is None
    assert not line.json()["content"].startswith("#")
    markdown = client.post(f"{draft_url}/export", json={"format": "md"})
    assert markdown.status_code == 200, markdown.text
    assert markdown.json()["filename"] == "校外教學通知.md"
    assert markdown.json()["content"].startswith("# 校外教學通知")

    assert _metrics(client) == {
        "questions_last_7_days": 2,
        "cited_answer_rate": 0.5,
        "refusal_rate": 0.5,
        "draft_approval_rate": 1.0,
        "open_unanswered": 0,
        # 回饋 5 分鐘加首次匯出 15 分鐘。
        "saved_minutes": 20,
    }
    log = client.get(draft_url).json()["audit_log"]
    assert [(entry["action"], entry["actor_role"]) for entry in log] == [
        ("create", "teacher"),
        ("submit", "teacher"),
        ("approve", "manager"),
        ("export", "teacher"),
    ]


def test_agent_draft_needs_manager_after_rejection(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """MCP 代理草稿被退回並修改後仍不可自評，須主管核准才可匯出。"""
    created = draft.create_draft(
        api_conn,
        DraftCreate(draft_type="activity_record", title="紀錄", points=["要點"]),
        role="mcp_agent",
        submit=True,
    )
    url = f"/api/drafts/{created.id}"
    rejected = client.post(
        f"{url}/reject",
        json={"content_version": created.content_version, "note": "請補充"},
        headers=MANAGER,
    )
    assert rejected.status_code == 200, rejected.text
    edited = client.put(url, json={"title": "紀錄", "content": "補充內文"})
    assert edited.status_code == 200, edited.text

    release = {"content_version": edited.json()["content_version"]}
    own = client.post(f"{url}/confirm", json=release)
    assert own.status_code == 409
    assert own.json()["error_code"] == "DRAFT_REQUIRES_APPROVAL"
    assert client.get(url).json() == edited.json()
    early = client.post(f"{url}/export", json={"format": "md"})
    assert early.json()["error_code"] == "DRAFT_NOT_APPROVED"

    assert client.post(f"{url}/submit").status_code == 200
    approved = client.post(f"{url}/approve", json=release, headers=MANAGER)
    assert approved.status_code == 200, approved.text
    # 首次匯出與已匯出後再次匯出都可行。
    assert client.post(f"{url}/export", json={"format": "md"}).status_code == 200
    assert client.post(f"{url}/export", json={"format": "line"}).status_code == 200


def test_model_load_failure_leaves_no_records(
    client: TestClient,
    api_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """真正的重排序器載入模型失敗時，提問與草稿都回 503 且不寫入。"""
    attempts: list[str] = []

    def broken(name: str, cache_dir: object) -> None:
        attempts.append(name)
        raise OSError("載入失敗")

    monkeypatch.setattr(qa.RerankingRetriever, "from_connection", _REAL_FROM_CONNECTION)
    monkeypatch.setattr(reranker, "_create_model", broken)

    def snapshot() -> list[list[tuple]]:
        tables = ("questions", "unanswered_questions", "drafts", "audit_log", "events")
        return [
            [tuple(row) for row in api_conn.execute(f"SELECT * FROM {table}")]
            for table in tables
        ]

    before = snapshot()
    requests = (
        ("/api/questions", {"query": ANSWERABLE}),
        (
            "/api/drafts",
            {"draft_type": "weekly_summary", "title": "標題", "points": ["要點"]},
        ),
    )
    for path, body in requests:
        response = client.post(path, json=body)
        assert response.status_code == 503, response.text
        assert response.json()["error_code"] == "MODEL_UNAVAILABLE"

    assert len(attempts) == len(requests)
    assert snapshot() == before
