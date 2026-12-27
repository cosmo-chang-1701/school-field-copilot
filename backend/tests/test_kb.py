"""文件分塊與入庫測試。"""

import pytest

from app import config, db
from app.services import kb
from app.services.errors import NotFoundError
from app.services.kb import chunk_document, insert_document


def test_heading_inside_code_fence_is_ignored() -> None:
    """圍欄程式碼區塊內的 # 不視為標題。"""
    content = "## 甲節\n\n```\n# 不是標題\n~~~\n## 也不是\n```\n\n#### 深層標題"

    chunks = chunk_document("文件", content)

    assert [c.section_path for c in chunks] == ["文件 > 甲節"]
    assert "# 不是標題" in chunks[0].content
    assert "## 也不是" in chunks[0].content
    assert "#### 深層標題" in chunks[0].content


def test_inline_triple_backticks_do_not_open_fence() -> None:
    """單行 ```x``` 不是圍欄開頭，其後的標題仍要切分。"""
    chunks = chunk_document("文件", "## 甲\n\n```x```\n\n## 乙\n\n內文。")

    assert [(c.section_path, c.content) for c in chunks] == [
        ("文件 > 甲", "```x```"),
        ("文件 > 乙", "內文。"),
    ]


def test_section_path_does_not_repeat_title() -> None:
    """與文件標題相同的 H1 不重複，沒有內文的章節不產生分塊。"""
    content = "前言。\r\n\r\n# 文件\r\n\r\n## 甲\r\n\r\n### 乙\r\n\r\n內文。\r\n\r\n## 丙\r\n\r\n丙文。"

    chunks = chunk_document("文件", content)

    assert [(c.section_path, c.content, c.chunk_index) for c in chunks] == [
        ("文件", "前言。", 0),
        ("文件 > 甲 > 乙", "內文。", 1),
        ("文件 > 丙", "丙文。", 2),
    ]


def test_plain_text_splits_on_blank_lines() -> None:
    """純文字依空白行切分，# 不視為標題。"""
    chunks = chunk_document("文件", "# 甲段\n \n乙段。", is_markdown=False)

    assert [c.content for c in chunks] == ["# 甲段", "乙段。"]
    assert {c.section_path for c in chunks} == {"文件"}


def test_long_text_is_cut_at_sentence_end() -> None:
    """含句號的長文在句末切分，重疊正確且可還原原文。"""
    overlap = config.CHUNK_OVERLAP_CHARS
    body = "".join(f"第{i}條規定內容說明文字。" for i in range(100))

    chunks = chunk_document("文件", body, is_markdown=False)

    assert len(chunks) > 2
    assert all(c.char_count <= config.CHUNK_MAX_CHARS for c in chunks)
    assert all(c.content.endswith("。") for c in chunks[:-1])
    assert all(
        prev.content[-overlap:] == nxt.content[:overlap]
        for prev, nxt in zip(chunks, chunks[1:])
    )
    assert chunks[0].content + "".join(c.content[overlap:] for c in chunks[1:]) == body


def test_long_text_without_punctuation_is_hard_cut(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """找不到句末時硬切在上限，去除重疊後可還原原文。"""
    monkeypatch.setattr(config, "CHUNK_MAX_CHARS", 10)
    monkeypatch.setattr(config, "CHUNK_OVERLAP_CHARS", 3)
    body = "一二三四五六七八九十" * 3

    chunks = chunk_document("文件", body, is_markdown=False)

    assert all(c.char_count == len(c.content) <= 10 for c in chunks)
    assert chunks[0].content + "".join(c.content[3:] for c in chunks[1:]) == body


@pytest.mark.parametrize(
    ("line", "name"),
    [
        ("# a #", "a"),
        ("# a # #", "a #"),
        ("# ##", "##"),
        ("# a#", "a#"),
        ("# a\t##  ", "a"),
        ("# x" + " " * 200_000 + "y", ("x" + " " * 200_000)[:200]),
    ],
)
def test_heading_trailing_hashes(line: str, name: str) -> None:
    """收尾的 # 須前有空白才去除；長空白行不會卡住。"""
    chunks = chunk_document("文件", f"{line}\n\n內文。")

    assert [c.section_path for c in chunks] == [f"文件 > {name}"]


def test_heading_name_is_capped_after_title_comparison() -> None:
    """路徑中的標題名稱限 200 字；同名 H1 以完整名稱比較。"""
    title = "甲" * 200
    content = f"# {title}\n\n內文。\n\n# {title}乙\n\n內文。"

    paths = [c.section_path for c in chunk_document(title, content)]

    assert paths == [title, f"{title} > {title}"]


def test_insert_document_writes_chunks_without_commit() -> None:
    """入庫寫入文件與分塊，交易由呼叫端控制。"""
    conn = db.connect(":memory:")
    db.init_schema(conn)

    document_id = insert_document(
        conn,
        title="文件",
        category="分類",
        published_date="2026-01-01",
        owner_role="教師",
        content="## 甲\n\n內文。",
    )
    rows = conn.execute(
        "SELECT document_id, content FROM chunks"
    ).fetchall()
    assert [tuple(row) for row in rows] == [(document_id, "內文。")]

    conn.rollback()
    assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
    conn.close()


def test_get_chunk_returns_content_and_document_info() -> None:
    """以 chunk_id 取原文與文件資訊；不存在時拋 CHUNK_NOT_FOUND。"""
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        document_id = kb.insert_document(
            conn,
            title="測試文件",
            category="測試",
            published_date="2000-01-01",
            owner_role="教學組",
            content="# 章節\n\n這是原文。",
        )
        chunk_id = conn.execute("SELECT id FROM chunks").fetchone()[0]
        chunk = kb.get_chunk(conn, chunk_id)
        with pytest.raises(NotFoundError) as caught:
            kb.get_chunk(conn, chunk_id + 1)
    finally:
        conn.close()

    assert (chunk.document_id, chunk.content) == (document_id, "這是原文。")
    assert (chunk.status, chunk.needs_update) == ("active", True)
    assert caught.value.code == "CHUNK_NOT_FOUND"
