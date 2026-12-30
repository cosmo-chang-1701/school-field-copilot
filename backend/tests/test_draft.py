"""草稿服務單元測試；標記 model 的項目需要本機已快取重排序模型。"""

import sqlite3
import time
from collections.abc import Callable, Iterator

import pytest

from app import config, db
from app.models import Citation, DraftCreate, DraftDetail, DraftUpdate, ExportRequest
from app.seed import seed
from app.services import draft, llm, qa
from app.services.errors import ConflictError
from app.services.reranker import RerankingRetriever, is_cached
from app.services.retriever import NgramBM25Retriever


needs_model = pytest.mark.skipif(
    not is_cached(),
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


_NOTICE = DraftCreate(
    draft_type="parent_notice",
    title="校外教學通知",
    date="3 月 5 日",
    location="科學館",
    audience="五年級家長",
    contact="教務處 分機 12",
    points=["請於 3/1 前繳交同意書", "費用 250 元"],
)


def _create_with_llm(
    monkeypatch: pytest.MonkeyPatch,
    chat: Callable[[list[dict[str, str]]], str],
    data: DraftCreate = _NOTICE,
) -> DraftDetail:
    """以假 LLM 建立草稿；術語表只含一筆「貴家長」。"""
    conn = db.connect(":memory:")
    db.init_schema(conn)
    seed(conn)
    conn.execute("DELETE FROM glossary")
    conn.execute(
        "INSERT INTO glossary (source_term, target_term)"
        " VALUES ('貴家長', '您')"
    )
    conn.commit()
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setattr(config, "LLM_MODEL", "m")

    def outside_transaction(messages: list[dict[str, str]]) -> str:
        assert not conn.in_transaction
        return chat(messages)

    monkeypatch.setattr(llm, "chat", outside_transaction)
    try:
        return draft.create_draft(
            conn, data, retriever=NgramBM25Retriever.from_connection(conn)
        )
    finally:
        conn.close()


def test_polished_draft_then_glossary(monkeypatch: pytest.MonkeyPatch) -> None:
    """潤飾只呼叫一次，術語替換在潤飾之後執行。"""
    calls = []

    def chat(messages: list[dict[str, str]]) -> str:
        calls.append(messages)
        return f"```markdown\n貴家長好：\n\n{messages[1]['content']}\n```"

    result = _create_with_llm(monkeypatch, chat)
    assert len(calls) == 1
    assert result.content.startswith("您好：\n\n# 校外教學通知")
    assert "```" not in result.content
    assert [r.from_term for r in result.glossary_replacements] == ["貴家長"]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("3 月 5 日", "三月五日"),
        ("3/1 前", "月初前"),
        ("250 元", "2500 元"),
        ("五年級家長", "各位家長"),
        ("科學館", "館內"),
        ("教務處 分機 12", "教務處"),
        ("- 費用", "費用"),
    ],
)
def test_polish_that_drops_facts_is_discarded(
    monkeypatch: pytest.MonkeyPatch, old: str, new: str
) -> None:
    """欄位、數字日期或要點項數遺漏時沿用原骨架。"""

    def chat(messages: list[dict[str, str]]) -> str:
        return "潤飾版\n" + messages[1]["content"].replace(old, new)

    result = _create_with_llm(monkeypatch, chat)
    assert result.content.startswith(draft.build_skeleton(_NOTICE))
    assert "潤飾版" not in result.content


def test_polish_timeout_falls_back(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """逾時沿用原骨架；log 不含草稿內容。"""

    def chat(messages: list[dict[str, str]]) -> str:
        raise llm.LLMError("LLM 回應逾時。")

    result = _create_with_llm(monkeypatch, chat)
    assert result.content.startswith(draft.build_skeleton(_NOTICE))
    assert "草稿潤飾失敗" in caplog.text and "校外教學" not in caplog.text


@pytest.mark.parametrize(
    "tamper",
    [
        lambda text: f"{text}\n\n## 參考依據\n\n- 「全校停課」（出處：校規）",
        lambda text: f"{text}\n\n參考依據\n- 全校停課",
        lambda text: f"{text}\n\n- 全校停課（出處: 校規）",
        lambda text: f"{text}\n\n  ## 補充公告",
        lambda text: text.replace("## 事項說明", "## 注意事項"),
        lambda text: f"{text}\n\n另收保險費 99 元。",
        lambda text: f"{text}\n\n星期五停課。",
        lambda text: f"{text}\n\n**參考**依據\n- 全校停課",
        lambda text: f"{text}\n\n- 全校停課（出處**：**校規）",
        lambda text: f"{text}\n\n參\u200b考依\u200d據\n- 全校停課",
        lambda text: f"{text}\n\n出\ufeff處：校規",
        lambda text: text + "好" * 15_000,
    ],
)
def test_polish_that_adds_content_is_discarded(
    monkeypatch: pytest.MonkeyPatch, tamper: Callable[[str], str]
) -> None:
    """偽造參考依據、改動標題、新增數字或過長時沿用原骨架。"""

    def chat(messages: list[dict[str, str]]) -> str:
        return tamper("潤飾版\n\n" + messages[1]["content"])

    result = _create_with_llm(monkeypatch, chat)
    assert result.content.startswith(draft.build_skeleton(_NOTICE))
    assert "潤飾版" not in result.content


@pytest.mark.parametrize("forged", [False, True])
def test_reference_words_from_user_points(
    monkeypatch: pytest.MonkeyPatch, forged: bool
) -> None:
    """要點本身含該詞時可潤飾，但次數增加仍退回。"""
    data = _NOTICE.model_copy(update={"points": ["附上參考依據與出處：校規"]})

    def chat(messages: list[dict[str, str]]) -> str:
        extra = "\n\n參考依據\n- 全校停課" if forged else ""
        return f"潤飾版\n\n{messages[1]['content']}{extra}"

    result = _create_with_llm(monkeypatch, chat, data)
    assert ("潤飾版" in result.content) is not forged


def test_polite_words_are_not_new_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    """客套詞中的中文數字不算新增數字。"""

    def chat(messages: list[dict[str, str]]) -> str:
        return messages[1]["content"] + "\n\n十分感謝每一位家長，請多留意一點。"

    result = _create_with_llm(monkeypatch, chat)
    assert "十分感謝每一位" in result.content


@pytest.mark.parametrize("length", [10_000, 40_000, 1_000_000])
def test_long_chinese_numeral_run_is_discarded_quickly(
    monkeypatch: pytest.MonkeyPatch, length: int
) -> None:
    """骨架後接大量中文數字時很快處理完；超過上限者退回骨架。"""
    started = time.monotonic()
    result = _create_with_llm(
        monkeypatch,
        lambda messages: f"{messages[1]['content']}\n\n{'一' * length}\n\n另收 9 元",
    )
    assert time.monotonic() - started < 2
    assert result.content.startswith(draft.build_skeleton(_NOTICE))
    assert "一一" not in result.content


@pytest.mark.parametrize("draft_type", ["parent_notice", "activity_record"])
def test_create_draft_can_submit_in_one_transaction(draft_type: str) -> None:
    """submit=True 直接成為 pending_review，稽核依序為 create、submit。"""
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        seed(conn)
        detail = draft.create_draft(
            conn,
            DraftCreate(draft_type=draft_type, title="測試", points=["要點"]),
            role="mcp_agent",
            retriever=NgramBM25Retriever.from_connection(conn),
            submit=True,
        )
    finally:
        conn.close()

    assert detail.status == "pending_review"
    assert [(a.action, a.actor_role) for a in detail.audit_log] == [
        ("create", "mcp_agent"),
        ("submit", "mcp_agent"),
    ]


def test_multiline_quotes_stay_inside_their_list_item() -> None:
    """引文續行縮排、空行不加空白；LINE 純文字保留層次。"""
    citation = Citation(
        id="c1",
        chunk_id=1,
        document_id=1,
        document_title="守則",
        section_path="規則",
        quote="下列行為一律禁止：\n- 擅自離校。\n\n- 帶訪客進教室。",
    )

    body = draft._append_references("內文", [citation])

    assert body == (
        "內文\n\n## 參考依據\n\n"
        "- 「下列行為一律禁止：\n  - 擅自離校。\n\n  - 帶訪客進教室。」（出處：規則）"
    )
    assert draft.to_line_text(body) == (
        "內文\n\n參考依據\n\n"
        "・「下列行為一律禁止：\n  ・擅自離校。\n\n  ・帶訪客進教室。」（出處：規則）"
    )


@pytest.mark.parametrize("draft_type", ["activity_record", "weekly_summary"])
def test_agent_draft_cannot_be_self_confirmed(draft_type: str) -> None:
    """MCP 代理建立的低風險草稿各狀態都不可自評；送審核准後可匯出。"""
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        seed(conn)
        detail = draft.create_draft(
            conn,
            DraftCreate(draft_type=draft_type, title="測試", points=["要點"]),
            role="mcp_agent",
            retriever=NgramBM25Retriever.from_connection(conn),
            submit=True,
        )

        def assert_refused() -> None:
            """任何角色、任何版本都回需要核准，狀態與稽核不變。"""
            before = draft.get_draft(conn, detail.id)
            for role in ("teacher", "admin", "manager"):
                for version in (before.content_version, "stale"):
                    with pytest.raises(ConflictError) as raised:
                        draft.confirm_draft(
                            conn, detail.id, role=role, content_version=version
                        )
                    assert raised.value.code == "DRAFT_REQUIRES_APPROVAL"
                    assert "主管核准" in raised.value.message
            assert draft.get_draft(conn, detail.id) == before

        assert_refused()
        draft.reject_draft(
            conn,
            detail.id,
            role="manager",
            content_version=detail.content_version,
            note="請補充",
        )
        assert_refused()
        draft.update_draft(
            conn, detail.id, DraftUpdate(title="修改", content="新內文"), role="teacher"
        )
        assert_refused()
        submitted = draft.submit_draft(conn, detail.id, role="teacher")
        assert_refused()
        approved = draft.approve_draft(
            conn,
            detail.id,
            role="manager",
            content_version=submitted.content_version,
        )
        assert approved.status == "approved"
        exported = draft.export_draft(
            conn, detail.id, ExportRequest(format="md"), role="teacher"
        )
        assert exported.status == "exported"
    finally:
        conn.close()


@pytest.mark.parametrize("status", ["self_confirmed", "exported", "approved"])
def test_agent_draft_export_requires_manager_approval(status: str) -> None:
    """舊資料中未經主管核准的 MCP 草稿不可匯出，資料不變。"""
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        seed(conn)
        detail = draft.create_draft(
            conn,
            DraftCreate(draft_type="weekly_summary", title="測試", points=["要點"]),
            role="mcp_agent",
            retriever=NgramBM25Retriever.from_connection(conn),
        )
        conn.execute(
            "UPDATE drafts SET status = ? WHERE id = ?", (status, detail.id)
        )
        conn.commit()
        before = draft.get_draft(conn, detail.id)
        events = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]

        with pytest.raises(ConflictError) as raised:
            draft.export_draft(
                conn, detail.id, ExportRequest(format="md"), role="teacher"
            )

        assert raised.value.code == "DRAFT_NOT_APPROVED"
        assert draft.get_draft(conn, detail.id) == before
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == events
    finally:
        conn.close()


_ITEM = "- 「下列行為一律禁止：\n  - 擅自離校。\n\n  - 帶訪客進教室。」（出處：守則 > 規則（試行））"
_SINGLE = "- 「請於三日前通知家長。」（出處：範本）"
_HEAD = "# 通知\n\n## 聯絡窗口\n\n王老師"


_PATHS = ["守則 > 規則（試行）", "範本", "守則 > 1）家長通知（校內）"]


@pytest.mark.parametrize(
    ("section", "expected"),
    [
        # 只有系統引文：連標題移除。
        (f"## 參考依據\n\n{_ITEM}\n{_SINGLE}", ""),
        ("## 參考依據\n", ""),
        ("## 參考依據\n\n- 「甲。」（出處：守則 > 1）家長通知（校內））", ""),
        ("## 參考依據\n\n- 「甲\u2028乙\x85丙。」（出處：範本）", ""),
        # 引文中的行本身以出處字樣結尾。
        ("## 參考依據\n\n- 「依「甲」（出處：範本）\n  乙。」（出處：範本）", ""),
        # 接在引文之後的附註保留，標題移除。
        (f"## 參考依據\n\n{_SINGLE}\n\n請家長簽回條。", "請家長簽回條。"),
        (f"## 參考依據\n\n{_ITEM}\n  備註：雨天照常。", "  備註：雨天照常。"),
        # 手寫內容的空白原樣保留。
        (f"## 參考依據\n\n{_SINGLE}\n\n甲  \n\n\n\n乙\n\n", "甲  \n\n\n\n乙\n\n"),
        # 段落止於下一個標題。
        (
            f"## 參考依據\n\n{_SINGLE}\n## 其他\n\n{_SINGLE}",
            f"## 其他\n\n{_SINGLE}",
        ),
        (
            f"## 參考依據\n\n{_SINGLE}\n\n### 備註\n\n{_SINGLE}",
            f"## 參考依據\n\n### 備註\n\n{_SINGLE}",
        ),
        # 只在子標題下手寫時保留標題。
        (
            "## 參考依據\n\n### 備註\n\n自備雨具",
            "## 參考依據\n\n### 備註\n\n自備雨具",
        ),
        (
            f"## 參考依據\n\n{_SINGLE}\n\n### 甲\n\n#### 乙\n\n自備雨具",
            "## 參考依據\n\n### 甲\n\n#### 乙\n\n自備雨具",
        ),
        # 子標題下沒有內容，或內容屬於下一個同級段落。
        (f"## 參考依據\n\n{_SINGLE}\n\n### 備註", "### 備註"),
        (
            f"## 參考依據\n\n{_SINGLE}\n\n### 備註\n\n## 其他\n\n自備雨具",
            "### 備註\n\n## 其他\n\n自備雨具",
        ),
        # 標題常見變體。
        (f"   ## 參考依據\n\n{_SINGLE}", ""),
        (f"## 參考依據 ##\n\n{_SINGLE}", ""),
        (f"## 參考依據：\n\n{_SINGLE}", ""),
        (f"## 參考依據:\n\n{_SINGLE}", ""),
        (f"## 參考依據： ##\n\n{_SINGLE}", ""),
        (f"    ## 參考依據\n\n{_SINGLE}", f"    ## 參考依據\n\n{_SINGLE}"),
        (f"## 參考依據說明\n\n{_SINGLE}", f"## 參考依據說明\n\n{_SINGLE}"),
        (f"## 參考依據\u3000\n\n{_SINGLE}", ""),
        (f"## 參考依據：\u3000\n\n{_SINGLE}", ""),
        # 縮排的標題也結束段落與構成子標題。
        (
            f"## 參考依據\n\n{_SINGLE}\n   ## 其他\n\n{_SINGLE}",
            f"   ## 其他\n\n{_SINGLE}",
        ),
        (
            f"## 參考依據\n\n{_SINGLE}\n\n  ### 備註\n\n自備雨具",
            "## 參考依據\n\n  ### 備註\n\n自備雨具",
        ),
        # 引文的縮排續行形似標題時仍屬引文。
        ("## 參考依據\n\n- 「甲\n  ## 乙\n  ### 丙\n  丁」（出處：範本）", ""),
        (
            f"## 參考依據\n\n- 「甲\n  ## 參考依據\n  乙」（出處：範本）\n{_SINGLE}",
            "",
        ),
        # 引文之前或之間的手寫內容留在標題下。
        (
            f"## 參考依據\n\n依本校行事曆。\n\n{_ITEM}",
            "## 參考依據\n\n依本校行事曆。",
        ),
        (
            f"## 參考依據\n\n{_SINGLE}\n- 自備雨具\n{_ITEM}",
            "## 參考依據\n\n- 自備雨具",
        ),
        # 不符系統格式或出處不在知識庫的清單行保留。
        ("## 參考依據\n\n- 「帶水」", "## 參考依據\n\n- 「帶水」"),
        (
            "## 參考依據\n\n- 「帶水」（出處：家長會）",
            "## 參考依據\n\n- 「帶水」（出處：家長會）",
        ),
        (
            "## 參考依據\n\n- 「帶水」（出處：範本）請留意（重要）",
            "## 參考依據\n\n- 「帶水」（出處：範本）請留意（重要）",
        ),
        (
            f"## 參考依據\n\n- 「自己寫的\n{_SINGLE}",
            "## 參考依據\n\n- 「自己寫的",
        ),
        # 標題被改寫或刪除時不移除任何內容。
        (f"## 依據\n\n{_SINGLE}", f"## 依據\n\n{_SINGLE}"),
        (f"### 參考依據\n\n{_SINGLE}", f"### 參考依據\n\n{_SINGLE}"),
        (_SINGLE, _SINGLE),
    ],
)
def test_strip_references(section: str, expected: str) -> None:
    """只移除參考依據標題與系統格式的引文，手寫內容保留。"""
    body = f"{_HEAD}\n\n{section}"

    stripped = draft._strip_references(body, _PATHS)

    assert stripped == (f"{_HEAD}\n\n{expected}" if expected else _HEAD)
    crlf = draft._strip_references(body.replace("\n", "\r\n"), _PATHS)
    assert crlf.replace("\r\n", "\n") == stripped


def _released_draft(
    conn: sqlite3.Connection, draft_type: str, audience: str
) -> int:
    """建立含參考依據且已核准的草稿。"""
    detail = draft.create_draft(
        conn,
        DraftCreate(
            draft_type=draft_type,
            title="校外教學",
            audience=audience,
            points=["要點"],
        ),
        retriever=NgramBM25Retriever.from_connection(conn),
    )
    path = conn.execute("SELECT section_path FROM chunks LIMIT 1").fetchone()[0]
    body = draft.build_skeleton(
        DraftCreate(draft_type=draft_type, title="校外教學", points=["要點"])
    )
    detail = draft.update_draft(
        conn,
        detail.id,
        DraftUpdate(
            title="校外教學",
            content=f"{body}\n\n## 參考依據\n\n- 「內部條文」（出處：{path}）",
        ),
        role="teacher",
    )
    detail = draft.submit_draft(conn, detail.id, role="teacher")
    draft.approve_draft(
        conn, detail.id, role="manager", content_version=detail.content_version
    )
    return detail.id


@pytest.mark.parametrize("draft_type", ["activity_record", "weekly_summary"])
@pytest.mark.parametrize(
    ("audience", "omitted"),
    [("全校家長", True), ("家 長代表", True), ("全校教師", False), ("", False)],
)
def test_export_for_parents_omits_references(
    draft_type: str, audience: str, omitted: bool
) -> None:
    """參與或分送對象含家長時，匯出不含參考依據，儲存內容不變。"""
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        seed(conn)
        draft_id = _released_draft(conn, draft_type, audience)
        before = draft.get_draft(conn, draft_id).content
        assert "## 參考依據" in before

        for export_format in ("md", "line"):
            exported = draft.export_draft(
                conn, draft_id, ExportRequest(format=export_format), role="teacher"
            )
            assert ("參考依據" not in exported.content) is omitted
        assert draft.get_draft(conn, draft_id).content == before
    finally:
        conn.close()


@pytest.mark.parametrize("export_format", ["md", "line"])
def test_export_empty_after_stripping_is_refused(export_format: str) -> None:
    """移除參考依據後沒有內容時拒絕，狀態、稽核與事件不變。"""
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        seed(conn)
        draft_id = _released_draft(conn, "parent_notice", "全校家長")
        content = draft.get_draft(conn, draft_id).content
        conn.execute(
            "UPDATE drafts SET content = ? WHERE id = ?",
            (content[content.index("## 參考依據") :], draft_id),
        )
        conn.commit()
        before = draft.get_draft(conn, draft_id)
        events = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]

        with pytest.raises(ConflictError) as raised:
            draft.export_draft(
                conn,
                draft_id,
                ExportRequest(format=export_format),
                role="teacher",
            )

        assert raised.value.code == "EXPORT_EMPTY"
        assert draft.get_draft(conn, draft_id) == before
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == events
    finally:
        conn.close()


def test_polish_length_limit_is_configurable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """潤飾字數上限取自設定，超過時沿用骨架。"""
    data = DraftCreate(draft_type="weekly_summary", title="週報", points=["要點"])
    skeleton = draft.build_skeleton(data)
    polished = skeleton.replace("摘要如下", "摘要整理如下")
    monkeypatch.setattr(draft.llm, "chat", lambda messages: polished)

    assert draft._polish(data, skeleton) == polished
    monkeypatch.setattr(config, "DRAFT_POLISH_MAX_CHARS", len(polished) - 1)
    assert draft._polish(data, skeleton) == skeleton


def test_export_empty_only_when_references_were_removed() -> None:
    """沒有移除任何內容時，空白的匯出結果不回 EXPORT_EMPTY。"""
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        seed(conn)
        draft_id = _released_draft(conn, "parent_notice", "全校家長")
        conn.execute("UPDATE drafts SET content = '---' WHERE id = ?", (draft_id,))
        conn.commit()

        exported = draft.export_draft(
            conn, draft_id, ExportRequest(format="line"), role="teacher"
        )

        assert exported.content == ""
    finally:
        conn.close()
