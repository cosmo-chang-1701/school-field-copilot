"""FastAPI 入口。"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI

from app import db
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


app = FastAPI(title="校園現場陪跑助理 Field Copilot", lifespan=lifespan)
register_error_handlers(app)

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
