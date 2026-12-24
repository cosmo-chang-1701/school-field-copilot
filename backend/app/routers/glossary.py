"""術語表路由（唯讀）。

規格章節：第 8、11 節
實作里程碑：M2
"""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends

from app.models import GlossaryTerm
from app.routers.deps import get_conn
from app.services import kb

router = APIRouter(prefix="/glossary", tags=["glossary"])


@router.get("")
def list_glossary(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> list[GlossaryTerm]:
    """列出術語表。"""
    return kb.list_glossary(conn)
