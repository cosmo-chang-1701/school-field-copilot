"""FastAPI 入口。"""

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import config, db
from app.models import ErrorResponse
from app.routers import documents, drafts, glossary, metrics, questions, unanswered
from app.routers.deps import current_role, reject_cross_site
from app.routers.errors import register_error_handlers
from app.seed import seed


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """啟動時初始化資料表並寫入種子資料（皆可重複執行）。"""
    conn = db.connect()
    try:
        db.init_schema(conn)
        seed(conn)
    finally:
        conn.close()
    yield


# 與 frontend/nginx.conf 的允許清單一致：localhost、IPv4、方括號 IPv6，埠號可有可無。
_OCTET = r"(25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])"
_ALLOWED_HOST_RE = re.compile(
    rf"((?i:localhost)|({_OCTET}\.){{3}}{_OCTET}"
    r"|\[[0-9A-Fa-f.]*:[0-9A-Fa-f.]*:[0-9A-Fa-f:.]*\])(:[0-9]+)?"
)


class HostCheckMiddleware:
    """拒絕不在允許清單的 Host（防 DNS rebinding），適用所有路徑。"""

    def __init__(self, app: ASGIApp) -> None:
        """包住下一層 ASGI 應用程式。"""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Host 缺少、重複或不允許時回 421。"""
        if scope["type"] == "http":
            hosts = [value for name, value in scope["headers"] if name == b"host"]
            if len(hosts) != 1 or not _ALLOWED_HOST_RE.fullmatch(
                hosts[0].decode("latin-1")
            ):
                body = ErrorResponse(
                    error_code="HOST_NOT_ALLOWED",
                    message="僅接受以 localhost 或 IP 位址連線。",
                )
                await JSONResponse(body.model_dump(), status_code=421)(
                    scope, receive, send
                )
                return
        await self.app(scope, receive, send)


class BodyLimitMiddleware:
    """限制 /api 請求本體大小，上限為 UPLOAD_MAX_BYTES 的 3 倍加 64 KiB。

    3 倍容納中文以 \\uXXXX 跳脫送出的膨脹（2 倍），64 KiB 留給其他欄位與格式。

    先讀完（至多到上限）再交給應用程式，沒有 Content-Length 的請求也能擋下。
    """

    def __init__(self, app: ASGIApp) -> None:
        """包住下一層 ASGI 應用程式。"""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """超過上限回 413，否則原樣重播已讀的訊息。"""
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        limit = config.UPLOAD_MAX_BYTES * 3 + 65_536
        length = dict(scope["headers"]).get(b"content-length", b"")
        too_large = length.isdigit() and int(length) > limit
        messages: list[Message] = []
        size = 0
        while not too_large:
            message = await receive()
            messages.append(message)
            size += len(message.get("body", b""))
            too_large = size > limit
            if not message.get("more_body", False):
                break

        if too_large:
            body = ErrorResponse(
                error_code="CONTENT_TOO_LARGE", message="請求內容超過大小上限。"
            )
            await JSONResponse(body.model_dump(), status_code=413)(scope, receive, send)
            return

        pending = iter(messages)

        async def replay() -> Message:
            """先回傳已讀的訊息，讀完後交回原本的 receive。"""
            return next(pending, None) or await receive()

        await self.app(scope, replay, send)


app = FastAPI(title="校園現場陪跑助理 Field Copilot", lifespan=lifespan)
register_error_handlers(app)
app.add_middleware(BodyLimitMiddleware)
# 後加入者在外層：Host 不合法時不讀取請求本體。
app.add_middleware(HostCheckMiddleware)

# 整個 /api 都檢查角色，讓 GET 也會拒絕未知角色。
api = APIRouter(
    prefix="/api",
    dependencies=[Depends(reject_cross_site), Depends(current_role)],
)
for module in (documents, glossary, questions, unanswered, drafts, metrics):
    api.include_router(module.router)
app.include_router(api)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """健康檢查。"""
    return {"status": "ok"}
