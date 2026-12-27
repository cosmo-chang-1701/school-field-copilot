"""MCP 工具契約快照。

職責：由 server 的工具定義產生排序固定的 JSON。
規格章節：第 6 節
實作里程碑：M4

用法：python -m mcp_server.snapshot
"""

import asyncio
import json
from pathlib import Path

from mcp_server.server import server

SNAPSHOT_PATH = Path(__file__).resolve().parents[1] / "contracts" / "tools.snapshot.json"


def render() -> str:
    """回傳快照內容：工具依名稱排序，欄位用協定的 camelCase。"""
    tools = []
    for tool in asyncio.run(server.list_tools()):
        fields = tool.model_dump(mode="json", by_alias=True)
        # 只去掉工具層級的空欄位；schema 內的 "default": null 須保留。
        tools.append({key: value for key, value in fields.items() if value is not None})
    tools.sort(key=lambda tool: tool["name"])
    return (
        json.dumps({"tools": tools}, ensure_ascii=False, indent=2, sort_keys=True)
        + "\n"
    )


def main() -> None:
    """寫入快照檔。"""
    SNAPSHOT_PATH.write_text(render(), encoding="utf-8")


if __name__ == "__main__":
    main()
