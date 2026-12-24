"""知識庫文件路由。

職責：處理 HTTP 進出與權限；驗證與入庫邏輯在 services/kb.py。
規格章節：第 4、5.5、11 節
實作里程碑：M2
"""

import sqlite3
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, UploadFile

from app import config
from app.models import (
    DocumentDetail,
    DocumentPaste,
    DocumentStatusUpdate,
    DocumentSummary,
    Role,
)
from app.routers.deps import get_conn, require_roles
from app.services import kb


router = APIRouter(prefix="/documents", tags=["documents"])

Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
Editor = Annotated[Role, Depends(require_roles("admin", "manager"))]
DocumentId = Annotated[int, Path(ge=1, le=2**63 - 1)]
OptionalField = Annotated[str | None, Form(max_length=100)]


@router.get("")
def list_documents(conn: Conn) -> list[DocumentSummary]:
    """列出所有文件。"""
    return kb.list_documents(conn)


@router.get("/{document_id}")
def get_document(document_id: DocumentId, conn: Conn) -> DocumentDetail:
    """取得單一文件。"""
    return kb.get_document(conn, document_id)


@router.post("/upload", status_code=201)
def upload_document(
    role: Editor,
    conn: Conn,
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form()] = None,
    category: OptionalField = None,
    owner_role: OptionalField = None,
    doc_version: OptionalField = None,
    published_date: Annotated[date | None, Form()] = None,
) -> DocumentSummary:
    """上傳檔案入庫。"""
    return kb.upload_document(
        conn,
        filename=file.filename or "",
        data=file.file.read(config.UPLOAD_MAX_BYTES + 1),
        title=title,
        category=category,
        owner_role=owner_role,
        doc_version=doc_version,
        published_date=published_date,
        actor_role=role,
    )


@router.post("/paste", status_code=201)
def paste_document(body: DocumentPaste, role: Editor, conn: Conn) -> DocumentSummary:
    """貼上純文字入庫。"""
    return kb.paste_document(conn, actor_role=role, **body.model_dump())


@router.patch("/{document_id}/status")
def set_document_status(
    document_id: DocumentId,
    body: DocumentStatusUpdate,
    role: Editor,
    conn: Conn,
) -> DocumentSummary:
    """變更文件狀態。"""
    return kb.set_document_status(conn, document_id, body.status, actor_role=role)
