"""Host 允許清單與跨來源寫入阻擋。"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app import config
from app.main import app
from app.routers.deps import reject_cross_site
from app.routers.errors import PermissionDeniedError


@pytest.fixture(autouse=True)
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """路由的連線 dependency 指向暫存資料庫。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "guards.db")


@pytest.fixture
def plain() -> TestClient:
    """不執行 lifespan 的用戶端：只驗證進入路由前的檢查。"""
    return TestClient(app, base_url="http://localhost")


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "LocalHost:8000",
        "127.0.0.1:8000",
        "192.168.1.5",
        "[::1]:8000",
        "[fe80::1]",
    ],
)
def test_allowed_host(plain: TestClient, host: str) -> None:
    assert plain.get("/healthz", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize(
    "host",
    [
        "",
        "testserver",
        "evil.example",
        "localhost.evil.example",
        "127.0.0.1.evil.example",
        "999.1.1.1",
        "[evil]",
        "localhost:abc",
        "localhost@evil.example",
    ],
)
@pytest.mark.parametrize("path", ["/healthz", "/docs", "/openapi.json", "/api/drafts"])
def test_rejected_host(plain: TestClient, host: str, path: str) -> None:
    response = plain.get(path, headers={"Host": host})

    assert response.status_code == 421
    assert response.json()["error_code"] == "HOST_NOT_ALLOWED"


def _write(plain: TestClient, headers: dict[str, str]) -> int:
    """對無效的草稿 id 送審：通過來源檢查時停在參數驗證。"""
    return plain.post("/api/drafts/0/submit", headers=headers).status_code


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Sec-Fetch-Site": "same-origin", "Origin": "http://localhost:5173"},
        {"Sec-Fetch-Site": "none"},
        {"Origin": "http://localhost"},
        {"Origin": "http://localhost:80"},
        {"Origin": "http://LOCALHOST"},
        {"Origin": "https://localhost"},
        {"Host": "192.168.1.5:8080", "Origin": "http://192.168.1.5:8080"},
        {"Host": "192.168.1.5:80", "Origin": "http://192.168.1.5"},
        {"Host": "[::1]:5173", "Origin": "http://[::1]:5173"},
        {"Host": "localhost:443", "Origin": "https://localhost"},
    ],
)
def test_same_origin_write_passes(plain: TestClient, headers: dict[str, str]) -> None:
    # 422：已通過來源檢查，停在路徑參數驗證。
    assert _write(plain, headers) == 422


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Site": "same-site"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "cross-site", "Origin": "http://localhost"},
        {"Sec-Fetch-Site": ""},
        {"Origin": "null"},
        {"Origin": ""},
        {"Origin": "http://evil.example"},
        {"Origin": "http://localhost:1"},
        {"Origin": "http://127.0.0.1"},
        {"Origin": "http://localhost@evil.example"},
        {"Origin": "http://localhost/path"},
        {"Origin": "ftp://localhost"},
        {"Host": "localhost:443", "Origin": "http://localhost"},
        {"Origin": "http://localhost:100000"},
        {"Origin": "http://localhost:" + "9" * 5000},
        {"Host": "localhost:" + "9" * 5000, "Origin": "http://localhost"},
    ],
)
def test_other_origin_write_is_rejected(
    plain: TestClient, headers: dict[str, str]
) -> None:
    response = plain.post("/api/drafts/0/submit", headers=headers)

    assert response.status_code == 403
    assert response.json()["error_code"] == "CROSS_SITE"


@pytest.mark.parametrize(
    ("method", "path"),
    [("PUT", "/api/drafts/0"), ("PATCH", "/api/documents/0/status")],
)
def test_other_write_methods_are_checked(
    plain: TestClient, method: str, path: str
) -> None:
    response = plain.request(method, path, headers={"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403
    assert response.json()["error_code"] == "CROSS_SITE"


@pytest.mark.parametrize(
    ("method", "checked"),
    [("GET", False), ("HEAD", False), ("OPTIONS", False), ("DELETE", True)],
)
def test_only_safe_methods_are_exempt(method: str, checked: bool) -> None:
    request = Request(
        {
            "type": "http",
            "method": method,
            "headers": [(b"sec-fetch-site", b"cross-site")],
        }
    )
    if checked:
        with pytest.raises(PermissionDeniedError):
            reject_cross_site(request)
    else:
        reject_cross_site(request)


def test_duplicate_host_is_rejected(plain: TestClient) -> None:
    response = plain.get(
        "/healthz", headers=[("Host", "localhost"), ("Host", "localhost")]
    )

    assert response.status_code == 421


def test_host_is_checked_before_body_size(plain: TestClient) -> None:
    body = b"x" * (config.UPLOAD_MAX_BYTES * 3 + 65_536 + 1)

    response = plain.post("/api/drafts", content=body, headers={"Host": "evil.example"})

    assert response.status_code == 421
