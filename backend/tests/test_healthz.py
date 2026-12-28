"""健康檢查端點測試。"""

from fastapi.testclient import TestClient

from app.main import app


def test_healthz() -> None:
    """/healthz 回傳 200 與固定內容。"""
    response = TestClient(app, base_url="http://localhost").get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
