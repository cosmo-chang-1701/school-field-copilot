"""術語表 API 測試。"""

import sqlite3

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("role", ["teacher", "admin", "manager"])
def test_list_glossary(
    client: TestClient, api_conn: sqlite3.Connection, role: str
) -> None:
    """所有角色可讀，依 id 排序且與資料庫一致。"""
    response = client.get("/api/glossary", headers={"X-Demo-Role": role})

    assert response.status_code == 200
    rows = api_conn.execute(
        "SELECT id, source_term, target_term, note FROM glossary ORDER BY id"
    )
    assert response.json() == [dict(row) for row in rows]
    assert response.json()


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_glossary_is_read_only(client: TestClient, method: str) -> None:
    """術語表沒有寫入方法。"""
    response = client.request(method, "/api/glossary", headers={"X-Demo-Role": "admin"})

    assert response.status_code == 405
