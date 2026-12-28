"""API 共用基礎測試：角色、錯誤格式、交易、啟動與連線。"""

import importlib.util
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import config, db
from app.main import app
from app.models import FeedbackRequest, GlossaryReplacement, QuestionRequest
from app.routers import documents
from app.routers.deps import current_role, get_conn, reject_cross_site, require_roles
from app.routers.errors import INTERNAL_ERROR_MESSAGE, register_error_handlers
from app.services.errors import (
    ConflictError,
    InvalidInputError,
    NotFoundError,
    ServiceError,
    TooLargeError,
    UnavailableError,
)


def _small_app() -> FastAPI:
    """只含測試路由的小型應用。"""
    small = FastAPI(dependencies=[Depends(reject_cross_site)])
    register_error_handlers(small)

    @small.get("/role")
    def role(value: Annotated[str, Depends(current_role)]) -> str:
        """回傳目前角色。"""
        return value

    @small.get("/staff")
    def staff(value: Annotated[str, Depends(require_roles("admin", "manager"))]) -> str:
        """僅行政人員與主管可用。"""
        return value

    @small.get("/raise/{name}")
    def fail(name: str) -> None:
        """拋出指定類別的服務例外。"""
        errors = {
            cls.__name__: cls
            for cls in (
                InvalidInputError,
                NotFoundError,
                ConflictError,
                TooLargeError,
                UnavailableError,
            )
        }
        raise errors[name]("CODE", "訊息")

    @small.get("/http")
    def http() -> None:
        """拋出帶 headers 的 HTTP 例外。"""
        raise HTTPException(401, "需要驗證", headers={"X-Extra": "1"})

    @small.get("/boom")
    def boom() -> None:
        """拋出未預期的例外。"""
        raise RuntimeError("內部細節")

    @small.post("/feedback")
    def feedback(body: FeedbackRequest) -> None:
        """接收回饋。"""

    @small.post("/question")
    def question(body: QuestionRequest) -> None:
        """接收提問。"""

    return small


@pytest.fixture
def small() -> TestClient:
    """小型應用的測試用戶端。"""
    return TestClient(_small_app(), base_url="http://localhost", raise_server_exceptions=False)


def _outcome(response) -> tuple[int, str]:
    """取出狀態碼與錯誤代碼。"""
    return response.status_code, response.json()["error_code"]


def test_roles(small: TestClient) -> None:
    """缺省為 teacher；未知角色與權限不足分別回 403。"""
    assert small.get("/role").json() == "teacher"
    for value in ("mcp_agent", "Admin", ""):
        response = small.get("/role", headers={"X-Demo-Role": value})
        assert _outcome(response) == (403, "INVALID_ROLE")
    assert _outcome(small.get("/staff")) == (403, "FORBIDDEN")
    assert small.get("/staff", headers={"X-Demo-Role": "admin"}).json() == "admin"


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (InvalidInputError, 400),
        (NotFoundError, 404),
        (ConflictError, 409),
        (TooLargeError, 413),
        (UnavailableError, 503),
    ],
)
def test_service_errors(
    small: TestClient, error: type[ServiceError], status: int
) -> None:
    """服務例外依類別對應 HTTP 狀態。"""
    response = small.get(f"/raise/{error.__name__}")

    assert response.status_code == status
    assert response.json() == {"error_code": "CODE", "message": "訊息"}


def test_http_and_internal_errors(small: TestClient) -> None:
    """HTTP 例外保留 headers；未預期例外不外洩內容。"""
    response = small.get("/http")
    assert _outcome(response) == (401, "HTTP_401")
    assert response.headers["X-Extra"] == "1"

    response = small.get("/boom")
    assert response.status_code == 500
    assert response.json() == {
        "error_code": "INTERNAL_ERROR",
        "message": INTERNAL_ERROR_MESSAGE,
    }


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/question", {"query": "機密內容" * 200}),
        ("/feedback", {"rating": "機密內容"}),
        ("/feedback", {"rating": "unhelpful", "saved_minutes": 5}),
    ],
)
def test_validation_error_does_not_echo_input(
    small: TestClient, path: str, body: dict[str, object]
) -> None:
    """驗證錯誤只列欄位位置與原因。"""
    response = small.post(path, json=body)

    assert _outcome(response) == (422, "VALIDATION_ERROR")
    assert response.json()["message"].startswith("body")
    assert "機密內容" not in response.text


def test_cross_site_write_is_rejected(small: TestClient) -> None:
    """跨站寫入回 403，讀取不受影響。"""
    headers = {"Sec-Fetch-Site": "cross-site"}

    response = small.post("/question", json={"query": "問"}, headers=headers)

    assert _outcome(response) == (403, "CROSS_SITE")
    assert small.get("/role", headers=headers).status_code == 200


def test_glossary_replacement_names() -> None:
    """兩種名稱皆可建構，序列化一律用 from。"""
    by_name = GlossaryReplacement(from_term="甲", to="乙", count=1)
    by_alias = GlossaryReplacement.model_validate({"from": "甲", "to": "乙", "count": 1})

    assert by_name == by_alias
    assert by_name.model_dump() == {"from": "甲", "to": "乙", "count": 1}
    with pytest.raises(ValidationError):
        FeedbackRequest(rating="needs_human", saved_minutes=5)


def test_transaction_commits_and_rolls_back() -> None:
    """成功時寫入，例外時整筆回滾並重拋。"""
    conn = db.connect(":memory:")
    db.init_schema(conn)
    with db.transaction(conn):
        db.write_event(conn, event_type="test", role="teacher", payload={"n": "中文"})

    with pytest.raises(RuntimeError):
        with db.transaction(conn):
            db.write_audit(
                conn,
                entity_type="draft",
                entity_id=1,
                action="submit",
                actor_role="teacher",
            )
            raise RuntimeError("中止")

    assert not conn.in_transaction
    assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == 0
    row = conn.execute("SELECT payload_json, is_seed FROM events").fetchone()
    assert tuple(row) == ('{"n": "中文"}', 0)
    conn.close()


def _counts(conn: sqlite3.Connection) -> list[int]:
    """各資料表筆數。"""
    return [
        conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in db.TABLES
    ]


def test_repeated_startup_does_not_duplicate_seed(
    client: TestClient, api_conn: sqlite3.Connection
) -> None:
    """lifespan 重複啟動不重複寫入種子資料。"""
    before = _counts(api_conn)
    assert any(before)

    with TestClient(app, base_url="http://localhost"):
        pass

    assert _counts(api_conn) == before


def test_connection_usable_across_threads() -> None:
    """check_same_thread=False 的連線可在其他執行緒使用。"""
    conn = db.connect(":memory:", check_same_thread=False)
    with ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(lambda: conn.execute("SELECT 1").fetchone()[0]).result() == 1
    conn.close()


def test_main_api_applies_role_and_cross_site_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """app.main 掛在 /api 下的路由都套用角色與跨站檢查。"""
    # 在路由副本上加探針，再以獨立模組重新執行 app.main 的組裝。
    monkeypatch.setattr(documents.router, "routes", list(documents.router.routes))
    documents.router.add_api_route("/_probe/x", lambda: "ok", methods=["GET", "POST"])
    spec = importlib.util.find_spec("app.main")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    probe = TestClient(module.app, base_url="http://localhost")
    url = "/api/documents/_probe/x"

    assert probe.get(url).status_code == 200
    response = probe.get(url, headers={"X-Demo-Role": "x"})
    assert _outcome(response) == (403, "INVALID_ROLE")
    response = probe.post(url, headers={"Sec-Fetch-Site": "cross-site"})
    assert _outcome(response) == (403, "CROSS_SITE")


def test_get_conn_crosses_threads_and_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """逐請求連線可在其他執行緒使用，dependency 結束後關閉。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "deps.db")
    dependency = get_conn()
    conn = next(dependency)

    with ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(lambda: conn.execute("SELECT 1").fetchone()[0]).result() == 1

    with pytest.raises(StopIteration):
        next(dependency)
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")
