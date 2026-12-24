"""API 測試共用 fixture。"""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services import qa
from app.services.retriever import NgramBM25Retriever


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """使用暫存資料庫與字面檢索、且已執行 lifespan 的測試用戶端。"""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "api.db")
    monkeypatch.setattr(
        qa.RerankingRetriever, "from_connection", NgramBM25Retriever.from_connection
    )
    monkeypatch.setattr(config, "RETRIEVAL_MIN_SCORE", 0.125)
    monkeypatch.setattr(config, "RETRIEVAL_HIGH_SCORE", 0.178)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def api_conn(client: TestClient) -> Iterator[sqlite3.Connection]:
    """連到 client 所用資料庫的連線，供斷言使用。"""
    connection = db.connect()
    yield connection
    connection.close()
