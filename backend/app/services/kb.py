"""知識庫服務。

職責：文件分塊、上傳與貼上入庫、格式檢查與防 XSS。
規格章節：第 5.1、5.5 節
實作里程碑：M1（分塊與入庫）、M2（上傳與格式檢查）
"""

import re
import sqlite3
from dataclasses import dataclass

from app import config, db

_HEADING_RE = re.compile(r"^ {0,3}(#{1,3})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_SENTENCE_ENDS = ("。", "！", "？", "\n")


@dataclass(frozen=True)
class ChunkDraft:
    """尚未寫入資料庫的文件分塊。"""

    section_path: str
    chunk_index: int
    content: str
    char_count: int


def _markdown_sections(title: str, content: str) -> list[tuple[str, str]]:
    """依 H1–H3 切出（章節路徑, 內文）；圍欄程式碼區塊內的 # 不視為標題。"""
    sections: list[tuple[str, str]] = []
    headings: list[tuple[int, str]] = []
    body: list[str] = []
    fence = ""

    def flush() -> None:
        """將目前累積的內文存為一節。"""
        names = [name for level, name in headings if not (level == 1 and name == title)]
        sections.append((" > ".join([title, *names]), "\n".join(body)))
        body.clear()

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
            flush()
            level = len(heading[1])
            headings[:] = [item for item in headings if item[0] < level]
            headings.append((level, heading[2].strip()))
            continue
        body.append(line)

    flush()
    return sections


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


def chunk_document(
    title: str, content: str, *, is_markdown: bool = True
) -> list[ChunkDraft]:
    """將文件切分為分塊；chunk_index 在整份文件內從 0 連續編號。"""
    text = content.replace("\r\n", "\n")
    if is_markdown:
        sections = _markdown_sections(title, text)
    else:
        sections = [(title, part) for part in re.split(r"\n\s*\n", text)]

    chunks: list[ChunkDraft] = []
    for section_path, body in sections:
        body = body.strip()
        if not body:
            continue
        for piece in _split_long_text(body):
            chunks.append(ChunkDraft(section_path, len(chunks), piece, len(piece)))
    return chunks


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
