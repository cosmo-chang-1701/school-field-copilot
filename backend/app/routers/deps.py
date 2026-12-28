"""路由共用的 dependency。

職責：逐請求資料庫連線、X-Demo-Role 權限檢查與跨站請求阻擋。
規格章節：第 4 節
實作里程碑：M2
"""

import re
import sqlite3
from collections.abc import Callable, Iterator
from typing import Annotated, get_args

from fastapi import Depends, Header, Request

from app import db
from app.models import Role
from app.routers.errors import PermissionDeniedError

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_SAME_SITE_VALUES = frozenset({"same-origin", "none"})
_DEFAULT_PORTS = {"http": 80, "https": 443}
# 主機名稱（或方括號 IPv6）與選填的埠號。
_AUTHORITY = r"(\[[^\]/@]*\]|[^\[\]:/?#@]+)(?::([0-9]{1,5}))?"
_ORIGIN_RE = re.compile(rf"(https?)://{_AUTHORITY}", re.IGNORECASE)
_HOST_RE = re.compile(_AUTHORITY)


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


def _origin_matches_host(origin: str, host: str) -> bool:
    """比對 Origin 與 Host 的主機與埠號；省略的埠號依 Origin 的協定補上。"""
    source = _ORIGIN_RE.fullmatch(origin)
    target = _HOST_RE.fullmatch(host)
    if not source or not target:
        return False
    default = _DEFAULT_PORTS[source[1].lower()]
    return (source[2].lower(), int(source[3] or default)) == (
        target[1].lower(),
        int(target[2] or default),
    )


def reject_cross_site(request: Request) -> None:
    """阻擋其他網站透過瀏覽器送出的寫入請求。

    有 Sec-Fetch-Site 時只接受 same-origin 與 none；沒有時（如以 http 連區網 IP）
    改比對 Origin 與 Host。兩個標頭都沒有視為非瀏覽器呼叫端。
    """
    if request.method in _SAFE_METHODS:
        return
    site = request.headers.get("sec-fetch-site")
    origin = request.headers.get("origin")
    if site is not None:
        allowed = site in _SAME_SITE_VALUES
    else:
        allowed = origin is None or _origin_matches_host(
            origin, request.headers.get("host", "")
        )
    if not allowed:
        raise PermissionDeniedError("CROSS_SITE", "不接受跨站請求。")
