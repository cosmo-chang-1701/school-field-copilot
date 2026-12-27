"""文件草稿路由。"""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.models import (
    DraftCreate,
    DraftDetail,
    DraftStatus,
    DraftSummary,
    DraftUpdate,
    ExportRequest,
    ExportResult,
    ReleaseRequest,
    ReviewRequest,
    Role,
)
from app.routers.deps import current_role, get_conn, require_roles
from app.services import draft

router = APIRouter(prefix="/drafts", tags=["drafts"])

Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
AnyRole = Annotated[Role, Depends(current_role)]
Manager = Annotated[Role, Depends(require_roles("manager"))]
# 上限為 SQLite 整數範圍，避免溢位。
DraftId = Annotated[int, Path(ge=1, le=2**63 - 1)]


@router.post("", status_code=201)
def create(body: DraftCreate, conn: Conn, role: AnyRole) -> DraftDetail:
    """建立草稿。"""
    return draft.create_draft(conn, body, role=role)


@router.get("")
def index(conn: Conn, status: DraftStatus | None = None) -> list[DraftSummary]:
    """列出草稿。"""
    return draft.list_drafts(conn, status=status)


@router.get("/{draft_id}")
def show(draft_id: DraftId, conn: Conn) -> DraftDetail:
    """讀取單一草稿。"""
    return draft.get_draft(conn, draft_id)


@router.put("/{draft_id}")
def update(
    draft_id: DraftId, body: DraftUpdate, conn: Conn, role: AnyRole
) -> DraftDetail:
    """編輯草稿。"""
    return draft.update_draft(conn, draft_id, body, role=role)


@router.post("/{draft_id}/submit")
def submit(draft_id: DraftId, conn: Conn, role: AnyRole) -> DraftDetail:
    """送審。"""
    return draft.submit_draft(conn, draft_id, role=role)


@router.post("/{draft_id}/confirm")
def confirm(
    draft_id: DraftId, body: ReleaseRequest, conn: Conn, role: AnyRole
) -> DraftDetail:
    """低風險草稿自評確認。"""
    return draft.confirm_draft(
        conn, draft_id, role=role, content_version=body.content_version
    )


@router.post("/{draft_id}/approve")
def approve(
    draft_id: DraftId, body: ReviewRequest, conn: Conn, role: Manager
) -> DraftDetail:
    """主管核准。"""
    return draft.approve_draft(
        conn,
        draft_id,
        role=role,
        content_version=body.content_version,
        note=body.note,
    )


@router.post("/{draft_id}/reject")
def reject(
    draft_id: DraftId, body: ReviewRequest, conn: Conn, role: Manager
) -> DraftDetail:
    """主管退回。"""
    return draft.reject_draft(
        conn,
        draft_id,
        role=role,
        content_version=body.content_version,
        note=body.note,
    )


@router.post("/{draft_id}/export")
def export(
    draft_id: DraftId, body: ExportRequest, conn: Conn, role: AnyRole
) -> ExportResult:
    """匯出草稿。"""
    return draft.export_draft(conn, draft_id, body, role=role)
