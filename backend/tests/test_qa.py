"""抽取式問答、引文校驗與拒答測試。"""

import json
import sqlite3
from collections.abc import Iterator

import pytest

from app import config, db
from app.models import AnswerSentence, Citation
from app.seed import seed
from app.services.errors import InvalidInputError
from app.services.kb import insert_document
from app.services import llm, qa
from app.services.qa import (
    ask,
    build_answer,
    filter_sentences,
    verify_citation,
    verify_sentence,
)
from app.services.retriever import Chunk, NgramBM25Retriever, SearchHit

SOURCE = "校外教學應於活動日前 21 天提出申請。"


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    """含種子資料的記憶體資料庫。"""
    connection = db.connect(":memory:")
    db.init_schema(connection)
    seed(connection)
    yield connection
    connection.close()


@pytest.fixture(autouse=True)
def literal_retrieval(monkeypatch: pytest.MonkeyPatch) -> None:
    """預設檢索器改為字面檢索並固定其門檻，單元測試不需模型。"""
    monkeypatch.setattr(
        qa.RerankingRetriever, "from_connection", NgramBM25Retriever.from_connection
    )
    monkeypatch.setattr(config, "RETRIEVAL_MIN_SCORE", 0.125)
    monkeypatch.setattr(config, "RETRIEVAL_HIGH_SCORE", 0.178)


class FixedRetriever:
    """回傳固定結果的檢索器。"""

    def __init__(self, hits: list[SearchHit]) -> None:
        """記下要回傳的結果。"""
        self.hits = hits

    def search(self, query: str, top_k: int = 3) -> list[SearchHit]:
        """忽略查詢，回傳固定結果。"""
        return self.hits[:top_k]


def _fixed(conn: sqlite3.Connection, score: float) -> FixedRetriever:
    """以第一個分塊與指定分數建立檢索器。"""
    chunk = NgramBM25Retriever.from_connection(conn)._chunks[0]
    return FixedRetriever([SearchHit(chunk, score)])


def _citation(citation_id: str, chunk_id: int, quote: str) -> Citation:
    """建立測試用引文。"""
    return Citation(
        id=citation_id,
        chunk_id=chunk_id,
        document_id=1,
        document_title="測試文件",
        section_path="測試文件",
        quote=quote,
    )


def test_verify_citation() -> None:
    """正規化後的子字串才算數，且長度須達下限。"""
    assert verify_citation("活動日前  ２１ 天提出", SOURCE)
    assert not verify_citation("活動日前 30 天提出", SOURCE)
    assert not verify_citation("21 天", SOURCE)


def test_verify_sentence() -> None:
    """4-gram 覆蓋率與短句例外。"""
    assert verify_sentence("應於活動日前 21 天提出申請", [SOURCE])
    assert not verify_sentence("免費提供全校師生晚餐", [SOURCE])
    assert not verify_sentence("任何句子", [])
    assert not verify_sentence("。", [SOURCE])
    assert verify_sentence("21天", [SOURCE])
    assert not verify_sentence("不可", [SOURCE])
    # 不跨 quote 串接出 4-gram。
    assert not verify_sentence("乙丙丁戊", ["甲乙丙", "丁戊己"])


def test_partial_failure_keeps_valid_sentences() -> None:
    """無效引文與幻覺句被剔除，有效句子保留。"""
    sentences = [
        AnswerSentence(text="應於活動日前 21 天提出申請", citation_ids=["c1", "c9"]),
        AnswerSentence(text="免費提供全校師生晚餐", citation_ids=["c1"]),
        AnswerSentence(text="應於活動日前 30 天提出申請", citation_ids=["c2"]),
        AnswerSentence(text="校外教學應於活動日前", citation_ids=["c3"]),
    ]
    citations = [
        _citation("c1", 1, SOURCE),
        _citation("c2", 1, "應於活動日前 30 天提出申請"),
        _citation("c3", 99, SOURCE),
    ]

    kept, used = filter_sentences(sentences, citations, {1: SOURCE})

    assert [(s.text, s.citation_ids) for s in kept] == [
        ("應於活動日前 21 天提出申請", ["c1"])
    ]
    assert [c.id for c in used] == ["c1"]


def test_all_sentences_invalid_is_refused(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """校驗後沒有任何句子時拒答。"""
    monkeypatch.setattr(config, "CITATION_NGRAM_MIN_COVERAGE", 1.01)

    result = build_answer(conn, "校外教學申請表", retriever=_fixed(conn, 0.9))

    assert result.refused and result.confidence == "low" and result.message
    assert result.sentences == [] and result.citations == []


def test_low_top_score_is_refused(conn: sqlite3.Connection) -> None:
    """Top-1 低於門檻或沒有命中時拒答。"""
    low = _fixed(conn, config.RETRIEVAL_MIN_SCORE - 0.001)
    for retriever in (low, FixedRetriever([])):
        result = build_answer(conn, "校外教學申請表", retriever=retriever)
        assert result.refused and result.confidence == "low" and result.message
        assert result.sentences == [] and result.citations == []


def test_confidence_levels(conn: sqlite3.Connection) -> None:
    """依 Top-1 分數決定信心，作答時沒有訊息。"""
    for score, confidence in (
        (config.RETRIEVAL_HIGH_SCORE, "high"),
        (config.RETRIEVAL_MIN_SCORE, "medium"),
    ):
        result = build_answer(conn, "校外教學", retriever=_fixed(conn, score))
        assert not result.refused and result.message == ""
        assert result.confidence == confidence and result.top_score == score


def test_answer_quotes_are_verbatim(conn: sqlite3.Connection) -> None:
    """引文為分塊逐字片段，id 依序編號，句數不超過上限。"""
    result = build_answer(conn, "事假要提前幾天申請？")

    assert 0 < len(result.sentences) <= config.ANSWER_MAX_SENTENCES
    assert [c.id for c in result.citations] == [
        f"c{n}" for n in range(1, len(result.citations) + 1)
    ]
    for citation in result.citations:
        content = conn.execute(
            "SELECT content FROM chunks WHERE id = ?", (citation.chunk_id,)
        ).fetchone()[0]
        assert citation.quote in content


def test_list_markers_and_markup_are_removed(conn: sqlite3.Connection) -> None:
    """清單符號不進引文；text 去掉粗體與反引號，重複句只留一次。"""
    insert_document(
        conn,
        title="清單文件",
        category="測試",
        published_date="2026-01-01",
        owner_role="主任",
        content="- **飲水機**每週清洗一次。\n- **飲水機**每週清洗一次。\n- 太短。",
    )
    retriever = NgramBM25Retriever.from_connection(conn)

    result = build_answer(conn, "飲水機清洗", retriever=retriever)

    quotes = [c.quote for c in result.citations if c.document_title == "清單文件"]
    assert quotes == ["**飲水機**每週清洗一次。"]
    assert "飲水機每週清洗一次。" in [s.text for s in result.sentences]


def test_overlap_fragment_is_not_quoted(conn: sqlite3.Connection) -> None:
    """長章節後一塊開頭的重疊半句不被引用。"""
    sentences = [f"第{n}項飲水機保養紀錄須由承辦人員逐項填寫並簽名確認。" for n in range(30)]
    document_id = insert_document(
        conn,
        title="長章節文件",
        category="測試",
        published_date="2026-01-01",
        owner_role="主任",
        content="".join(sentences),
    )
    chunks = [
        c
        for c in NgramBM25Retriever.from_connection(conn)._chunks
        if c.document_id == document_id
    ]
    assert len(chunks) > 1
    assert not any(chunks[1].content.startswith(s) for s in sentences)

    result = build_answer(
        conn, "飲水機保養", retriever=FixedRetriever([SearchHit(chunks[1], 0.9)])
    )

    assert result.citations
    assert all(c.quote in sentences for c in result.citations)


def test_blank_query_raises(conn: sqlite3.Connection) -> None:
    """空白查詢不接受。"""
    for query in ("", "  \n "):
        with pytest.raises(ValueError):
            ask(conn, query)


@pytest.mark.parametrize(
    "line",
    ["一、二年級由導師帶隊前往。", "1、2 年級由導師帶隊前往。"],
)
def test_parallel_numbers_are_not_stripped(
    conn: sqlite3.Connection, line: str
) -> None:
    """並列數字不是清單符號；真正的清單符號仍會移除。"""
    document_id = insert_document(
        conn,
        title="並列數字文件",
        category="測試",
        published_date="2026-01-01",
        owner_role="主任",
        content=f"{line}\n一、帶隊教師應清點人數。\n2、出發前應確認名冊。",
    )
    chunk = next(
        c
        for c in NgramBM25Retriever.from_connection(conn)._chunks
        if c.document_id == document_id
    )

    result = build_answer(
        conn, "帶隊", retriever=FixedRetriever([SearchHit(chunk, 0.9)])
    )

    assert [c.quote for c in result.citations] == [
        line,
        "帶隊教師應清點人數。",
        "出發前應確認名冊。",
    ]


@pytest.mark.parametrize("query", ["？", "。，！", " ?! … "])
def test_punctuation_only_query_raises(
    conn: sqlite3.Connection, query: str
) -> None:
    """只含標點或符號的查詢不接受，也不寫入。"""
    before = conn.total_changes

    with pytest.raises(ValueError):
        ask(conn, query)

    assert conn.total_changes == before


def test_ask_rolls_back_when_a_write_fails(conn: sqlite3.Connection) -> None:
    """最後一筆寫入失敗時，提問與事件一併回滾。"""
    conn.execute(
        "CREATE TRIGGER fail_unanswered BEFORE INSERT ON unanswered_questions"
        " BEGIN SELECT RAISE(ABORT, 'forced failure'); END"
    )
    tables = ("questions", "events", "unanswered_questions")

    def counts() -> list[int]:
        return [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables]

    before = counts()

    with pytest.raises(sqlite3.IntegrityError, match="forced failure"):
        ask(conn, "火星基地的氧氣存量")

    assert counts() == before and not conn.in_transaction


def test_build_answer_does_not_write(conn: sqlite3.Connection) -> None:
    """build_answer 只讀不寫。"""
    before = conn.total_changes

    for query in ("事假要提前幾天申請？", "火星基地的氧氣存量"):
        assert build_answer(conn, query).question_id is None

    assert conn.total_changes == before


def test_ask_records_question_and_event(conn: sqlite3.Connection) -> None:
    """作答時寫入提問與事件，不建立未解問題。"""
    count = "SELECT COUNT(*) FROM unanswered_questions"
    before = conn.execute(count).fetchone()[0]

    result = ask(conn, "事假要提前幾天申請？", role="admin")

    assert not result.refused and not conn.in_transaction
    row = conn.execute(
        "SELECT * FROM questions WHERE id = ?", (result.question_id,)
    ).fetchone()
    assert (row["role"], row["is_seed"], row["refused"]) == ("admin", 0, 0)
    assert json.loads(row["answer_json"]) == [s.model_dump() for s in result.sentences]
    assert json.loads(row["citations_json"]) == [c.model_dump() for c in result.citations]
    payload = conn.execute(
        "SELECT payload_json FROM events ORDER BY id DESC LIMIT 1"
    ).fetchone()[0]
    assert json.loads(payload) == {"question_id": result.question_id, "refused": False}
    assert conn.execute(count).fetchone()[0] == before


def test_resolved_question_reopens_as_new_row(conn: sqlite3.Connection) -> None:
    """同題累加次數；結案後再問則新增一筆。"""
    select = (
        "SELECT ask_count, status, question_id FROM unanswered_questions"
        " WHERE normalized_query = '火星基地的氧氣存量' ORDER BY id"
    )
    ask(conn, "火星基地的氧氣存量？")
    second = ask(conn, "火星基地的氧氣存量")
    assert [tuple(r) for r in conn.execute(select)] == [(2, "open", second.question_id)]

    with conn:
        conn.execute("UPDATE unanswered_questions SET status = 'resolved'")
    third = ask(conn, "火星基地的氧氣存量")

    assert [tuple(r) for r in conn.execute(select)] == [
        (2, "resolved", second.question_id),
        (1, "open", third.question_id),
    ]


def test_seed_answers_match_models(conn: sqlite3.Connection) -> None:
    """合成提問的 JSON 符合模型，且通過同一套引文校驗。"""
    contents = dict(conn.execute("SELECT id, content FROM chunks").fetchall())
    rows = conn.execute("SELECT answer_json, citations_json FROM questions").fetchall()
    assert rows

    for row in rows:
        sentences = [AnswerSentence(**s) for s in json.loads(row["answer_json"])]
        citations = [Citation(**c) for c in json.loads(row["citations_json"])]
        assert filter_sentences(sentences, citations, contents) == (sentences, citations)


QUESTION = "事假要提前幾天申請？"
S1 = "事假應至少提前三個工作日申請。"
S2 = "未獲核定前不得擅自離校。"
S3 = "**代課安排**由教學組確認。"


def _enable_llm(monkeypatch: pytest.MonkeyPatch, reply: str | Exception) -> list:
    """開啟 LLM 並以假回覆取代呼叫；回傳收到的訊息清單。"""
    calls: list = []

    def chat(messages: list[dict[str, str]]) -> str:
        calls.append(messages)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(config, "LLM_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setattr(config, "LLM_MODEL", "m")
    monkeypatch.setattr(llm, "chat", chat)
    return calls


def _reply(*picks: tuple[int, str], **extra: object) -> str:
    """組出模型回覆的 JSON。"""
    citations = [{"chunk_id": cid, "quote": quote} for cid, quote in picks]
    return json.dumps({"citations": citations, **extra}, ensure_ascii=False)


def _rules(content: str = f"{S1}{S2}\n- {S3}") -> FixedRetriever:
    """回傳單一固定分塊（id 7）的檢索器。"""
    chunk = Chunk(
        chunk_id=7,
        document_id=1,
        document_title="規則",
        section_path="規則 > 請假",
        chunk_index=0,
        content=content,
    )
    return FixedRetriever([SearchHit(chunk, 0.9)])


def _picked(
    conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
    reply: str,
    retriever: FixedRetriever | None = None,
) -> list[str]:
    """以假回覆作答，確認句子與引文一一對應後回傳引文原句。"""
    _enable_llm(monkeypatch, reply)
    result = build_answer(conn, QUESTION, retriever=retriever or _rules())
    quotes = [c.quote for c in result.citations]
    ids = [f"c{n}" for n in range(1, len(quotes) + 1)]
    assert [c.id for c in result.citations] == ids
    assert [s.citation_ids for s in result.sentences] == [[cid] for cid in ids]
    assert [s.text for s in result.sentences] == [q.replace("**", "") for q in quotes]
    assert result.refused is not bool(quotes)
    return quotes


def test_llm_answer_is_built_from_picked_originals(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """引文中繼資料取自分塊；段落送給模型。"""
    calls = _enable_llm(monkeypatch, f"```json\n{_reply((7, S3))}\n```")

    result = build_answer(conn, QUESTION, retriever=_rules())

    assert not result.refused and result.confidence == "high"
    assert [s.text for s in result.sentences] == ["代課安排由教學組確認。"]
    (citation,) = result.citations
    assert (citation.quote, citation.chunk_id) == (S3, 7)
    assert (citation.document_title, citation.section_path) == ("規則", "規則 > 請假")
    assert S2 in json.loads(calls[0][1]["content"])["段落"][0]["content"]


@pytest.mark.parametrize(
    ("picks", "expected"),
    [
        ([(7, "得擅自離校。")], [S2]),
        ([(7, "應至少提前三個")], [S1]),
        ([(7, S3), (7, S1)], [S3, S1]),
        ([(7, S1), (7, "提前三個工作日申請")], [S1]),
        ([(7, S1 + S2)], [S1, S2]),
        ([(7, f"{S2}\n- {S3}")], [S2, S3]),
        ([(99, S1), (7, S2)], [S2]),
    ],
    ids=["截斷否定", "截斷", "挑選順序", "去重", "跨完整句", "跨行", "未知分塊"],
)
def test_llm_picks_become_full_sentences(
    conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
    picks: list[tuple[int, str]],
    expected: list[str],
) -> None:
    """模型挑的片段一律擴成完整原句。"""
    assert _picked(conn, monkeypatch, _reply(*picks)) == expected


def test_llm_written_text_never_appears(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """改寫數字或否定的引文被丟棄，多餘欄位中的文字被忽略。"""
    reply = _reply(
        (7, "事假應至少提前一個工作日申請。"),
        (7, "未獲核定前可以擅自離校。"),
        (7, S1),
        answer="事假免申請。",
        sentences=[{"text": "事假免申請。", "citations": []}],
    )

    assert _picked(conn, monkeypatch, reply) == [S1]


def test_llm_picks_are_capped(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """超過句數上限時保留模型排在前面的句子。"""
    monkeypatch.setattr(config, "ANSWER_MAX_SENTENCES", 2)

    reply = _reply((7, S3), (7, S2), (7, S1))

    assert _picked(conn, monkeypatch, reply) == [S3, S2]


def test_llm_repeated_sentence_is_kept_once(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """只差標點的重複原句只留第一句。"""
    first, second = "請假應事先提出申請。", "請假，應事先提出申請！"
    retriever = _rules(f"{first}{second}")

    reply = _reply((7, first), (7, second))

    assert _picked(conn, monkeypatch, reply, retriever) == [first]


@pytest.mark.parametrize(
    "reply",
    [
        _reply(),
        _reply((-1, S1)),
        _reply((7, "事假免提前三個工作日申請")),
        _reply((7, "假應")),
        _reply((7, "工作日申請。未獲核定前")),
    ],
    ids=["空陣列", "未知分塊", "非原文", "過短", "跨兩句各一部分"],
)
def test_llm_answer_without_valid_sentence_is_refused(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch, reply: str
) -> None:
    """沒有選中任何原句時拒答，不退回抽取式。"""
    _enable_llm(monkeypatch, reply)
    result = build_answer(conn, QUESTION, retriever=_rules())
    assert result.refused and result.confidence == "low"
    assert not result.sentences and not result.citations


@pytest.mark.parametrize(
    "reply",
    [
        llm.LLMError("逾時"),
        "不是 JSON",
        "[]",
        "{}",
        '{"sentences": []}',
        '{"citations": "x"}',
        '{"citations": [{"chunk_id": "1", "quote": "a"}]}',
        '{"citations": [{"chunk_id": 1}]}',
    ],
)
def test_llm_failure_falls_back_to_extraction(
    conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    reply: str | Exception,
) -> None:
    """呼叫失敗或格式不符時結果與抽取式相同；log 不含提問與回覆。"""
    expected = build_answer(conn, QUESTION)
    _enable_llm(monkeypatch, reply)
    assert build_answer(conn, QUESTION) == expected
    assert "問答挑句失敗" in caplog.text
    assert QUESTION not in caplog.text and "不是 JSON" not in caplog.text


def test_llm_not_called_below_threshold_or_when_opted_out(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """低於門檻直接拒答；use_llm=False 走抽取式。"""
    expected = build_answer(conn, QUESTION)
    calls = _enable_llm(monkeypatch, _reply())
    assert build_answer(conn, QUESTION, retriever=_fixed(conn, 0.01)).refused
    assert build_answer(conn, QUESTION, use_llm=False) == expected
    assert not calls


def test_search_passages_filters_by_threshold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """只回傳達門檻的段落且不寫入；空白查詢沿用 EMPTY_QUERY。"""
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        seed(conn)
        retriever = NgramBM25Retriever.from_connection(conn)
        changes = conn.total_changes
        monkeypatch.setattr(config, "RETRIEVAL_MIN_SCORE", 0.125)
        found = qa.search_passages(conn, "事假一年有幾天？", retriever=retriever)
        monkeypatch.setattr(config, "RETRIEVAL_MIN_SCORE", 1.1)
        empty = qa.search_passages(conn, "事假一年有幾天？", retriever=retriever)
        with pytest.raises(InvalidInputError) as caught:
            qa.search_passages(conn, "？！ ", retriever=retriever)
        assert conn.total_changes == changes
    finally:
        conn.close()

    assert found and all(hit.score >= 0.125 for hit in found)
    assert empty == []
    assert caught.value.code == "EMPTY_QUERY"
