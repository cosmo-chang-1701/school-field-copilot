"""路由共用的 dependency。

職責：逐請求資料庫連線、X-Demo-Role 權限檢查與跨站請求阻擋。
規格章節：第 4 節
實作里程碑：M2
"""

import sqlite3
from collections.abc import Callable, Iterator
from typing import Annotated, get_args

from fastapi import Depends, Header, Request

from app import db
from app.models import Role
from app.routers.errors import PermissionDeniedError

_WRITE_METHODS = frozenset({"POST", "PUT", "PATCH"})


def get_conn() -> Iterator[sqlite3.Connection]:
    """提供逐請求連線，請求結束時關閉。"""
    # 同步 dependency 與 endpoint 可能在不同執行緒執行。
    conn = db.connect(check_same_thread=False)
    try:
        yield conn
    finally:
        conn.close()


def current_role(
    x_demo_role: Annotated[str | None, Header()] = None,
) -> Role:
    """讀取 X-Demo-Role；缺少時視為 teacher，未知角色回 403。"""
    if x_demo_role is None:
        return "teacher"
    if x_demo_role not in get_args(Role):
        raise PermissionDeniedError("INVALID_ROLE", "未知的角色。")
    return x_demo_role


def require_roles(*roles: Role) -> Callable[..., Role]:
    """建立只允許指定角色的 dependency，通過時回傳角色。"""

    def check(role: Annotated[Role, Depends(current_role)]) -> Role:
        """角色不在允許清單時回 403。"""
        if role not in roles:
            raise PermissionDeniedError("FORBIDDEN", "目前的角色無權執行此操作。")
        return role

    return check


def reject_cross_site(request: Request) -> None:
    """阻擋瀏覽器標示為跨站的寫入請求。"""
    if (
        request.method in _WRITE_METHODS
        and request.headers.get("sec-fetch-site") == "cross-site"
    ):
        raise PermissionDeniedError("CROSS_SITE", "不接受跨站請求。")
