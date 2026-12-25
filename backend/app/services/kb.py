"""知識庫服務。

職責：文件分塊、上傳與貼上入庫、格式檢查、文件查詢與狀態標記、術語表查詢。
內容一律以純文字儲存，不做 HTML 轉換；跳脫與渲染安全由前端負責。
規格章節：第 5.1、5.5 節
實作里程碑：M1（分塊與入庫）、M2（上傳與格式檢查）
"""

import re
import sqlite3
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timezone
from itertools import islice

from app import config, db
from app.models import (
    ChunkDetail,
    DocumentDetail,
    DocumentSummary,
    GlossaryTerm,
)
from app.services.errors import (
    ConflictError,
    InvalidInputError,
    NotFoundError,
    TooLargeError,
)

# 結尾的 # 交給 _heading_name 處理；放進正則會在長空白行上二次方回溯
_HEADING_RE = re.compile(r"^ {0,3}(#{1,3})[ \t]+(.+)$")
_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_SENTENCE_ENDS = ("。", "！", "？", "\n")

_UPLOAD_EXTENSIONS = (".md", ".txt")
# C0 與 DEL（保留 tab、LF、CR）；單獨的代理字元無法以 UTF-8 儲存，一併拒絕
_BINARY_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]")
_TITLE_MAX_CHARS = 200
# section_path 中單一標題名稱的上限，避免超長標題隨章節數放大
_HEADING_MAX_CHARS = 200
_SUMMARY_COLUMNS = (
    "id, title, category, doc_version, published_date, owner_role, status,"
    " is_seed, created_at, updated_at"
)


@dataclass(frozen=True)
class ChunkDraft:
    """尚未寫入資料庫的文件分塊。"""

    section_path: str
    chunk_index: int
    content: str
    char_count: int


def _heading_name(text: str) -> str:
    """去除標題結尾的收尾 #（前面須有空白或 tab）與前後空白。"""
    text = text.rstrip(" \t")
    body = text.rstrip("#")
    if body != text and body.endswith((" ", "\t")):
        text = body.rstrip(" \t")
    return text.strip()


def _markdown_sections(title: str, content: str) -> Iterator[tuple[str, str]]:
    """依 H1–H3 逐一產出有內文的（章節路徑, 內文）。

    圍欄程式碼區塊內的 # 不視為標題。
    """
    headings: list[tuple[int, str]] = []
    body: list[str] = []
    fence = ""

    def flush() -> Iterator[tuple[str, str]]:
        """取出目前累積的內文；空白內文不組章節路徑。"""
        text = "\n".join(body).strip()
        body.clear()
        if not text:
            return
        names = [
            name[:_HEADING_MAX_CHARS]
            for level, name in headings
            if not (level == 1 and name == title)
        ]
        yield " > ".join([title, *names]), text

    for line in content.split("\n"):
        fence_match = _FENCE_RE.match(line)
        if fence:
            # 結束圍欄須為同一符號、長度不短於開頭，且後面沒有其他文字
            if (
                fence_match
                and fence_match[1].startswith(fence)
                and not fence_match[2].strip()
            ):
                fence = ""
        elif fence_match and not (
            # 反引號圍欄的 info string 不得含反引號（例如單行 ```x```）
            fence_match[1].startswith("`") and "`" in fence_match[2]
        ):
            fence = fence_match[1]
        elif heading := _HEADING_RE.match(line):
            yield from flush()
            level = len(heading[1])
            headings[:] = [item for item in headings if item[0] < level]
            headings.append((level, _heading_name(heading[2])))
            continue
        body.append(line)

    yield from flush()


def _split_long_text(text: str) -> list[str]:
    """超過上限的內文做滑動切分，相鄰兩塊重疊 CHUNK_OVERLAP_CHARS 字。"""
    max_chars = config.CHUNK_MAX_CHARS
    overlap = config.CHUNK_OVERLAP_CHARS
    if not 0 <= overlap < max_chars:
        raise ValueError("CHUNK_OVERLAP_CHARS 必須大於等於 0 且小於 CHUNK_MAX_CHARS")

    pieces: list[str] = []
    start = 0
    while len(text) - start > max_chars:
        limit = start + max_chars
        # 終點須超過「起點 + overlap」，否則下一塊無法前進
        end = max(text.rfind(mark, start + overlap, limit) for mark in _SENTENCE_ENDS) + 1
        if end <= start + overlap:
            end = limit
        pieces.append(text[start:end])
        start = end - overlap
    pieces.append(text[start:])
    return pieces


def _iter_chunks(title: str, content: str, *, is_markdown: bool) -> Iterator[ChunkDraft]:
    """逐一產出分塊，讓只需計數的呼叫端可以提早停止。"""
    text = content.replace("\r\n", "\n")
    if is_markdown:
        sections = _markdown_sections(title, text)
    else:
        sections = [(title, part) for part in re.split(r"\n\s*\n", text)]

    index = 0
    for section_path, body in sections:
        body = body.strip()
        if not body:
            continue
        for piece in _split_long_text(body):
            yield ChunkDraft(section_path, index, piece, len(piece))
            index += 1


def chunk_document(
    title: str, content: str, *, is_markdown: bool = True
) -> list[ChunkDraft]:
    """將文件切分為分塊；chunk_index 在整份文件內從 0 連續編號。"""
    return list(_iter_chunks(title, content, is_markdown=is_markdown))


def insert_document(
    conn: sqlite3.Connection,
    *,
    title: str,
    category: str,
    published_date: str,
    owner_role: str,
    content: str,
    doc_version: str = "1.0",
    status: str = "active",
    is_markdown: bool = True,
    is_seed: bool = False,
) -> int:
    """寫入文件與分塊並回傳文件 id；不自行 commit，由呼叫端管理交易。"""
    now = db.utc_now()
    cursor = conn.execute(
        "INSERT INTO documents (title, category, doc_version, published_date,"
        " owner_role, content, status, is_seed, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            title,
            category,
            doc_version,
            published_date,
            owner_role,
            content,
            status,
            int(is_seed),
            now,
            now,
        ),
    )
    document_id = cursor.lastrowid
    conn.executemany(
        "INSERT INTO chunks (document_id, section_path, chunk_index, content,"
        " char_count) VALUES (?, ?, ?, ?, ?)",
        [
            (document_id, c.section_path, c.chunk_index, c.content, c.char_count)
            for c in chunk_document(title, content, is_markdown=is_markdown)
        ],
    )
    return document_id


def _today() -> date:
    """回傳 UTC 當天日期。"""
    return datetime.now(timezone.utc).date()


def _needs_update(status: str, published_date: str) -> bool:
    """判定待更新：已標記，或發布日超過 DOCUMENT_STALE_DAYS 天；封存文件不列。"""
    if status == "archived":
        return False
    if status == "needs_update":
        return True
    age = _today() - date.fromisoformat(published_date)
    return age.days > config.DOCUMENT_STALE_DAYS


def _summary(row: sqlite3.Row) -> DocumentSummary:
    """由 documents 資料列組出摘要。"""
    return DocumentSummary(
        **dict(row), needs_update=_needs_update(row["status"], row["published_date"])
    )


def _not_found() -> NotFoundError:
    """找不到文件的錯誤。"""
    return NotFoundError("DOCUMENT_NOT_FOUND", "找不到指定的文件。")


def _title_exists() -> ConflictError:
    """同名文件的錯誤。"""
    return ConflictError("DOCUMENT_TITLE_EXISTS", "已有同名文件（含已封存）。")


def list_documents(conn: sqlite3.Connection) -> list[DocumentSummary]:
    """依 id 列出所有文件。"""
    rows = conn.execute(f"SELECT {_SUMMARY_COLUMNS} FROM documents ORDER BY id")
    return [_summary(row) for row in rows]


def get_document(conn: sqlite3.Connection, document_id: int) -> DocumentDetail:
    """回傳含內文的文件；不存在時拋出 NotFoundError。"""
    row = conn.execute(
        f"SELECT {_SUMMARY_COLUMNS}, content FROM documents WHERE id = ?",
        (document_id,),
    ).fetchone()
    if row is None:
        raise _not_found()
    return DocumentDetail(
        **dict(row), needs_update=_needs_update(row["status"], row["published_date"])
    )


def get_chunk(conn: sqlite3.Connection, chunk_id: int) -> ChunkDetail:
    """回傳分塊原文與所屬文件資訊；不存在時拋出 NotFoundError。"""
    row = conn.execute(
        "SELECT c.id AS chunk_id, c.content, c.section_path, d.id AS document_id,"
        " d.title AS document_title, d.doc_version, d.published_date, d.owner_role,"
        " d.status FROM chunks c JOIN documents d ON d.id = c.document_id"
        " WHERE c.id = ?",
        (chunk_id,),
    ).fetchone()
    if row is None:
        raise NotFoundError("CHUNK_NOT_FOUND", "找不到指定的段落。")
    return ChunkDetail(
        **dict(row), needs_update=_needs_update(row["status"], row["published_date"])
    )


def list_glossary(conn: sqlite3.Connection) -> list[GlossaryTerm]:
    """依 id 列出術語表。"""
    rows = conn.execute(
        "SELECT id, source_term, target_term, note FROM glossary ORDER BY id"
    )
    return [GlossaryTerm(**dict(row)) for row in rows]


def _check_size(size: int) -> None:
    """內容位元組數超過上限時拒絕。"""
    if size > config.UPLOAD_MAX_BYTES:
        raise TooLargeError("CONTENT_TOO_LARGE", "內容超過大小上限。")


def _check_knowledge_base_room(conn: sqlite3.Connection, added: int) -> None:
    """加入 added 個分塊後，未封存文件的分塊總數不得超過重排序候選上限。"""
    total = conn.execute(
        "SELECT COUNT(*) FROM chunks c JOIN documents d ON d.id = c.document_id"
        " WHERE d.status != 'archived'"
    ).fetchone()[0]
    if total + added > config.RERANK_CANDIDATES:
        raise ConflictError(
            "KNOWLEDGE_BASE_FULL", "知識庫分塊總數已達上限，請先封存部分文件。"
        )


def _normalize_title(title: str) -> str:
    """NFC、壓縮空白並去頭尾；不合格時拒絕。"""
    # 控制字元須在壓縮空白前檢查，否則部分會被當成空白吃掉；tab 與換行視為空白
    has_control = any(
        unicodedata.category(char) in ("Cc", "Cs") and char not in "\t\r\n"
        for char in title
    )
    normalized = " ".join(unicodedata.normalize("NFC", title).split())
    if has_control or not 0 < len(normalized) <= _TITLE_MAX_CHARS:
        raise InvalidInputError(
            "INVALID_TITLE",
            f"標題不可空白、超過 {_TITLE_MAX_CHARS} 字或含控制字元。",
        )
    return normalized


def _clean_field(value: str | None, default: str) -> str:
    """選填欄位去頭尾，空白時套用預設；含控制字元時拒絕。"""
    value = value or ""
    if any(unicodedata.category(char) in ("Cc", "Cs") for char in value):
        raise InvalidInputError(
            "INVALID_FIELD", "分類、負責角色與版本不可含控制字元。"
        )
    return value.strip() or default


def _create_document(
    conn: sqlite3.Connection,
    *,
    title: str,
    content: str,
    is_markdown: bool,
    category: str | None,
    owner_role: str | None,
    doc_version: str | None,
    published_date: date | None,
    actor_role: str,
) -> DocumentSummary:
    """上傳與貼上共用：驗證已解碼的內容與標題後，在單一交易中入庫並稽核。"""
    content = content.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if _BINARY_RE.search(content):
        raise InvalidInputError("BINARY_CONTENT", "內容含有控制字元，請確認為純文字。")
    empty = InvalidInputError("EMPTY_CONTENT", "沒有可入庫的內容。")
    if not content.strip():
        raise empty
    # 分塊數與標題無關，此時標題尚未驗證故傳空字串；超過上限即停止
    chunks = _iter_chunks("", content, is_markdown=is_markdown)
    chunk_count = sum(1 for _ in islice(chunks, config.MAX_CHUNKS_PER_DOCUMENT + 1))
    if chunk_count == 0:
        raise empty
    title = _normalize_title(title)
    category = _clean_field(category, "未分類")
    owner_role = _clean_field(owner_role, "未指定")
    doc_version = _clean_field(doc_version, "1.0")
    if chunk_count > config.MAX_CHUNKS_PER_DOCUMENT:
        raise TooLargeError("TOO_MANY_CHUNKS", "文件分段過多，請拆成多份文件。")

    try:
        with db.transaction(conn):
            if conn.execute(
                "SELECT 1 FROM documents WHERE title = ?", (title,)
            ).fetchone():
                raise _title_exists()
            _check_knowledge_base_room(conn, chunk_count)
            document_id = insert_document(
                conn,
                title=title,
                category=category,
                published_date=(published_date or _today()).isoformat(),
                owner_role=owner_role,
                content=content,
                doc_version=doc_version,
                is_markdown=is_markdown,
            )
            db.write_audit(
                conn,
                entity_type="document",
                entity_id=document_id,
                action="create",
                actor_role=actor_role,
            )
    except sqlite3.IntegrityError as error:
        raise _title_exists() from error
    return get_document(conn, document_id)


def upload_document(
    conn: sqlite3.Connection,
    *,
    filename: str,
    data: bytes,
    actor_role: str,
    title: str | None = None,
    category: str | None = None,
    owner_role: str | None = None,
    doc_version: str | None = None,
    published_date: date | None = None,
) -> DocumentSummary:
    """上傳 .md／.txt 檔案入庫。

    data 只需包含前 UPLOAD_MAX_BYTES + 1 個位元組，即足以判斷是否超過上限。
    """
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    extension = next(
        (ext for ext in _UPLOAD_EXTENSIONS if name.lower().endswith(ext)), None
    )
    if extension is None:
        raise InvalidInputError("UNSUPPORTED_FILE_TYPE", "只接受 .md 或 .txt 檔案。")
    _check_size(len(data))
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise InvalidInputError("INVALID_ENCODING", "檔案必須是 UTF-8 編碼。") from error
    return _create_document(
        conn,
        title=name[: -len(extension)] if title is None else title,
        content=content,
        is_markdown=extension == ".md",
        category=category,
        owner_role=owner_role,
        doc_version=doc_version,
        published_date=published_date,
        actor_role=actor_role,
    )


def paste_document(
    conn: sqlite3.Connection,
    *,
    title: str,
    content: str,
    actor_role: str,
    category: str | None = None,
    owner_role: str | None = None,
    doc_version: str | None = None,
    published_date: date | None = None,
) -> DocumentSummary:
    """貼上純文字入庫。"""
    # surrogatepass：單獨的代理字元留給後續的控制字元檢查拒絕
    _check_size(len(content.encode("utf-8", "surrogatepass")))
    return _create_document(
        conn,
        title=title,
        content=content,
        is_markdown=False,
        category=category,
        owner_role=owner_role,
        doc_version=doc_version,
        published_date=published_date,
        actor_role=actor_role,
    )


def set_document_status(
    conn: sqlite3.Connection, document_id: int, status: str, *, actor_role: str
) -> DocumentSummary:
    """變更文件狀態並稽核；狀態相同時不寫入任何資料。"""
    with db.transaction(conn):
        row = conn.execute(
            "SELECT status FROM documents WHERE id = ?", (document_id,)
        ).fetchone()
        if row is None:
            raise _not_found()
        previous = row["status"]
        if previous != status:
            # 解除封存等同把分塊加回檢索範圍
            if previous == "archived":
                added = conn.execute(
                    "SELECT COUNT(*) FROM chunks WHERE document_id = ?",
                    (document_id,),
                ).fetchone()[0]
                _check_knowledge_base_room(conn, added)
            conn.execute(
                "UPDATE documents SET status = ?, updated_at = ? WHERE id = ?",
                (status, db.utc_now(), document_id),
            )
            db.write_audit(
                conn,
                entity_type="document",
                entity_id=document_id,
                action="set_status",
                actor_role=actor_role,
                note=f"{previous} -> {status}",
            )
    return get_document(conn, document_id)
