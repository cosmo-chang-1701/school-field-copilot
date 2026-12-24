"""看板指標路由。"""

from fastapi import APIRouter

router = APIRouter(prefix="/metrics", tags=["metrics"])
