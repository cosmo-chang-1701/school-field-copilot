"""MCP 工具契約測試。"""

import json

import pytest

from mcp_server import snapshot
from mcp_server.server import server

_NAMES = ["create_draft", "get_citation", "list_unanswered", "search_knowledge"]


def test_snapshot_matches_tool_definitions() -> None:
    """工具定義與快照一致；不一致時執行 python -m mcp_server.snapshot。"""
    assert snapshot.SNAPSHOT_PATH.read_text(encoding="utf-8") == snapshot.render()


def test_only_four_tools_with_annotations() -> None:
    """僅暴露 4 個工具，且只有 create_draft 會寫入。"""
    tools = json.loads(snapshot.render())["tools"]

    assert [tool["name"] for tool in tools] == _NAMES
    for tool in tools:
        read_only = tool["annotations"]["readOnlyHint"]
        assert read_only is (tool["name"] != "create_draft")
    assert tools[0]["annotations"]["destructiveHint"] is False


@pytest.mark.parametrize("name", _NAMES)
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", "renamed_tool"),
        ("description", "改過的說明"),
        ("parameters", {"type": "object", "properties": {}}),
        ("annotations", None),
    ],
)
def test_definition_change_breaks_contract(
    monkeypatch: pytest.MonkeyPatch, name: str, field: str, value: object
) -> None:
    """改名稱、說明、參數或 annotations 都會與快照不一致。"""
    monkeypatch.setattr(server._tool_manager.get_tool(name), field, value)

    assert snapshot.render() != snapshot.SNAPSHOT_PATH.read_text(encoding="utf-8")
