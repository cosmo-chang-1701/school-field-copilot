"""問答與回饋路由。

職責：提問與回饋的 HTTP 進出，業務邏輯在 services/qa.py。
規格章節：第 5.3、11 節
實作里程碑：M2
"""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.models import (
    AnswerResult,
    FeedbackRequest,
    FeedbackResult,
    QuestionRequest,
    Role,
)
from app.routers.deps import current_role, get_conn
from app.services import qa

router = APIRouter(prefix="/questions", tags=["questions"])


# 同步 def：由執行緒池執行，推論不會卡住 event loop。
@router.post("", response_model=AnswerResult)
def ask_question(
    body: QuestionRequest,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
    role: Annotated[Role, Depends(current_role)],
) -> AnswerResult:
    """提問；拒答同樣回 200。"""
    return qa.ask(conn, body.query, role=role)


@router.post("/{question_id}/feedback", response_model=FeedbackResult, status_code=201)
def submit_feedback(
    question_id: Annotated[int, Path(ge=1, le=2**63 - 1)],
    body: FeedbackRequest,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
    role: Annotated[Role, Depends(current_role)],
) -> FeedbackResult:
    """對一筆提問提交回饋。"""
    return qa.record_feedback(
        conn, question_id, body.rating, saved_minutes=body.saved_minutes, role=role
    )
