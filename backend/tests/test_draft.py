"""草稿服務單元測試；標記 model 的項目需要本機已快取重排序模型。"""

import sqlite3
from collections.abc import Iterator

import pytest

from app import config, db
from app.models import DraftCreate
from app.seed import seed
from app.services import draft, qa
from app.services.reranker import RerankingRetriever


def _model_cached() -> bool:
    """模型快取目錄中是否已有重排序模型的權重。"""
    repo = "models--" + config.RERANK_MODEL.replace("/", "--")
    return any((config.MODEL_CACHE_DIR / repo / "snapshots").glob("*/**/*.onnx"))


needs_model = pytest.mark.skipif(
    not _model_cached(),
    reason="模型快取中沒有重排序模型；先執行 run_eval.py 下載，"
    "或以 FIELD_COPILOT_MODEL_DIR 指定快取目錄",
)


def test_apply_glossary_single_pass_longest_first() -> None:
    """長詞優先、不二次替換，紀錄依首次出現順序。"""
    text, records = draft.apply_glossary(
        "甲乙與甲乙丙與甲乙", [("甲乙", "丙"), ("甲乙丙", "甲乙"), ("丙", "丁")]
    )
    assert text == "丙與甲乙與丙"
    assert [(r.from_term, r.to, r.count) for r in records] == [
        ("甲乙", "丙", 2),
        ("甲乙丙", "甲乙", 1),
    ]


def test_apply_glossary_without_terms_or_with_regex_chars() -> None:
    """空術語表原樣回傳；來源詞中的正則符號按字面比對。"""
    assert draft.apply_glossary("原文", []) == ("原文", [])
    assert draft.apply_glossary("a.c abc", [("a.c", "x")])[0] == "x abc"


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        ("# 標題\n## 小節 ##", "標題\n小節 ##"),
        ("> > 引用\n\n---\n* * *\n___\n結尾", "引用\n\n結尾"),
        ("```text\n程式\n```\n~~~", "程式"),
        ("**粗** __體__ `碼`", "粗 體 碼"),
        ("```重要```", "重要"),
        ("前\n```重要``` 事項\n後", "前\n重要 事項\n後"),
        ("__**重點**__ 與 __`碼`__", "重點 與 碼"),
        ("__https://example.org__", "https://example.org"),
        (
            "__[說明](https://example.org/__a__)__",
            "說明（https://example.org/__a__）",
        ),
        ("簽名：________", "簽名：________"),
        ("- 一\n  * 二\n+ 三", "・一\n  ・二\n・三"),
        ("![圖說](https://example.org/a.png)", "圖說"),
        ("[https://example.org](https://example.org)", "https://example.org"),
        ("[a@example.org](mailto:a@example.org)", "a@example.org"),
        ('[說明](https://example.org/a_(b) "提示")', "說明（https://example.org/a_(b)）"),
        ("[說明](https://example.org/__a__)", "說明（https://example.org/__a__）"),
        ("\n\n甲\n \n\n乙\n\n", "甲\n\n乙"),
    ],
)
def test_to_line_text(markdown: str, expected: str) -> None:
    """移除 Markdown 標記並保留可讀內容。"""
    assert draft.to_line_text(markdown) == expected


@pytest.mark.parametrize(
    ("draft_type", "label"),
    [
        ("parent_notice", "適用對象"),
        ("activity_record", "參與對象"),
        ("weekly_summary", "分送對象"),
    ],
)
def test_skeleton_labels_and_omitted_fields(draft_type: str, label: str) -> None:
    """各類型使用自己的標籤；空欄位省略，換行壓成空格。"""
    data = DraftCreate(
        draft_type=draft_type,
        title="標題\n續行",
        audience="全校\r\n師生",
        date="  ",
        points=["第一\n點"],
    )
    body = draft.build_skeleton(data)
    assert body.startswith("# 標題 續行\n\n")
    assert f"- {label}：全校 師生" in body
    assert "## 事項說明\n\n- 第一 點" in body
    assert "日期" not in body and "地點" not in body and "聯絡窗口" not in body


def test_risk_level() -> None:
    """只有家長通知是高風險。"""
    assert draft.risk_level_for("parent_notice") == "high"
    assert draft.risk_level_for("activity_record") == "low"
    assert draft.risk_level_for("weekly_summary") == "low"


@pytest.fixture(scope="module")
def model_conn() -> Iterator[sqlite3.Connection]:
    """含種子資料的記憶體資料庫。"""
    conn = db.connect(":memory:")
    db.init_schema(conn)
    seed(conn)
    yield conn
    conn.close()


@pytest.mark.model
@needs_model
@pytest.mark.parametrize(
    "draft_type", ["parent_notice", "activity_record", "weekly_summary"]
)
def test_type_questions_are_answered(
    model_conn: sqlite3.Connection, draft_type: str
) -> None:
    """真模型與現行門檻下，類型問題不拒答。"""
    retriever = RerankingRetriever.from_connection(model_conn)
    answer = qa.build_answer(
        model_conn, draft._TEMPLATES[draft_type].question, retriever=retriever
    )
    assert not answer.refused
    if draft_type == "parent_notice":
        assert answer.citations[0].document_title == "家長通知撰寫範本"
