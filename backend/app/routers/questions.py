"""問答與回饋路由。"""

from fastapi import APIRouter

router = APIRouter(prefix="/questions", tags=["questions"])
