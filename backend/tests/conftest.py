"""API 測試共用 fixture。"""

import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_LLM_SETTINGS = ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")
# 須在匯入 app 前清除，config 才不會讀到開發機的設定。
for _name in _LLM_SETTINGS:
    os.environ.pop(_name, None)

from app import config, db  # noqa: E402
from app.main import app  # noqa: E402
from app.services import qa  # noqa: E402
from app.services.retriever import NgramBM25Retriever  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def llm_disabled() -> Iterator[None]:
    """整個測試期間預設關閉 LLM，避免任何測試連外。"""
    with pytest.MonkeyPatch.context() as patch:
        for name in _LLM_SETTINGS:
            patch.setattr(config, name, "")
        yield


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """使用暫存資料庫與字面檢索、且已執行 lifespan 的測試用戶端。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "api.db")
    monkeypatch.setattr(
        qa.RerankingRetriever, "from_connection", NgramBM25Retriever.from_connection
    )
    monkeypatch.setattr(config, "RETRIEVAL_MIN_SCORE", 0.125)
    monkeypatch.setattr(config, "RETRIEVAL_HIGH_SCORE", 0.178)
    with TestClient(app, base_url="http://localhost") as test_client:
        yield test_client


@pytest.fixture
def api_conn(client: TestClient) -> Iterator[sqlite3.Connection]:
    """連到 client 所用資料庫的連線，供斷言使用。"""
    connection = db.connect()
    yield connection
    connection.close()
