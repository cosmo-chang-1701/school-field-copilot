"""未解問題路由。

職責：未解問題列表與結案的 HTTP 進出與權限檢查，業務邏輯在 services/qa.py。
規格章節：第 4、11 節
實作里程碑：M2
"""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.models import Role, UnansweredClose, UnansweredQuestion, UnansweredStatus
from app.routers.deps import get_conn, require_roles
from app.services import qa

router = APIRouter(prefix="/unanswered", tags=["unanswered"])


@router.get("", response_model=list[UnansweredQuestion])
def list_questions(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
    status: UnansweredStatus | None = None,
) -> list[UnansweredQuestion]:
    """列出未解問題，可依狀態篩選。"""
    return qa.list_unanswered(conn, status)


@router.patch("/{unanswered_id}", response_model=UnansweredQuestion)
def close_question(
    unanswered_id: Annotated[int, Path(ge=1, le=2**63 - 1)],
    body: UnansweredClose,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
    role: Annotated[Role, Depends(require_roles("admin", "manager"))],
) -> UnansweredQuestion:
    """結案一筆未解問題。"""
    return qa.close_unanswered(
        conn,
        unanswered_id,
        body.status,
        resolution_note=body.resolution_note,
        linked_document_id=body.linked_document_id,
        role=role,
    )
