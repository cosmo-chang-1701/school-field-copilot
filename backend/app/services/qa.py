"""問答服務。

職責：抽取式組裝、選配 LLM adapter、引文校驗與拒答。
規格章節：第 5.3 節
實作里程碑：M1（抽取式組裝、引文校驗、拒答與未解問題）、M2（選配 LLM adapter 與回饋）
"""

import json
import re
import sqlite3
from collections.abc import Mapping, Sequence

from app import config, db
from app.models import AnswerResult, AnswerSentence, Citation
from app.services.reranker import RerankingRetriever
from app.services.retriever import Chunk, Retriever, SearchHit, query_terms
from app.services.text import char_ngrams, normalize_text, strip_punctuation

REFUSAL_MESSAGE = (
    "在目前的知識庫中找不到可引用的依據，因此不提供答案。"
    "這個問題已列入未解問題，待行政人員處理。"
)

_SENTENCE_RE = re.compile(r"[^。！？\n]*(?:[。！？][」』”）】]*|\n|$)")
# 頓號後接數字時視為並列（如「一、二年級」「1、2 年級」），不當清單符號。
_LIST_MARKER_RE = re.compile(
    r"^\s*(?:[-*+•・]\s+|\d{1,2}[.)]\s+|\d{1,2}）\s*|\d{1,2}、(?!\s*\d)\s*"
    r"|[（(][一二三四五六七八九十\d]{1,3}[）)]\s*"
    r"|[一二三四五六七八九十]{1,3}、(?!\s*[二三四五六七八九十])\s*)"
)
_INLINE_MARKUP_RE = re.compile(r"\*\*|`")


def verify_citation(quote: str, chunk_content: str) -> bool:
    """正規化後 quote 夠長且為分塊內文的子字串。"""
    normalized = normalize_text(quote)
    return (
        len(normalized) >= config.CITATION_MIN_QUOTE_CHARS
        and normalized in normalize_text(chunk_content)
    )


def verify_sentence(text: str, quotes: Sequence[str]) -> bool:
    """以 4-gram 覆蓋率檢查答案句；不足 4 字時須為某一 quote 的子字串。"""
    sentence = strip_punctuation(text)
    stripped = [strip_punctuation(quote) for quote in quotes]
    if not sentence or not stripped:
        return False
    if len(sentence) < 4:
        return any(sentence in quote for quote in stripped)
    grams = set(char_ngrams(sentence, 4))
    supported = {gram for quote in stripped for gram in char_ngrams(quote, 4)}
    return len(grams & supported) / len(grams) >= config.CITATION_NGRAM_MIN_COVERAGE


def filter_sentences(
    sentences: Sequence[AnswerSentence],
    citations: Sequence[Citation],
    chunk_contents: Mapping[int, str],
) -> tuple[list[AnswerSentence], list[Citation]]:
    """剔除無效引文與缺乏依據的句子，只回傳仍被引用的引文。"""
    valid: dict[str, Citation] = {}
    for citation in citations:
        content = chunk_contents.get(citation.chunk_id)
        if content is not None and verify_citation(citation.quote, content):
            valid.setdefault(citation.id, citation)

    kept: list[AnswerSentence] = []
    for sentence in sentences:
        ids = [cid for cid in sentence.citation_ids if cid in valid]
        if verify_sentence(sentence.text, [valid[cid].quote for cid in ids]):
            kept.append(AnswerSentence(text=sentence.text, citation_ids=ids))

    used = {cid for sentence in kept for cid in sentence.citation_ids}
    return kept, [citation for cid, citation in valid.items() if cid in used]


def _starts_with_overlap(conn: sqlite3.Connection, chunk: Chunk) -> bool:
    """分塊開頭是否為同章節前一塊結尾的重疊內容。"""
    overlap = config.CHUNK_OVERLAP_CHARS
    if overlap <= 0 or len(chunk.content) < overlap:
        return False
    row = conn.execute(
        "SELECT content FROM chunks"
        " WHERE document_id = ? AND chunk_index = ? AND section_path = ?",
        (chunk.document_id, chunk.chunk_index - 1, chunk.section_path),
    ).fetchone()
    return row is not None and row["content"][-overlap:] == chunk.content[:overlap]


def _quotes(conn: sqlite3.Connection, chunk: Chunk) -> list[str]:
    """將分塊切成可引用的逐字句子。"""
    pieces = _SENTENCE_RE.findall(chunk.content)
    if _starts_with_overlap(conn, chunk):
        pieces = pieces[1:]
    quotes: list[str] = []
    for piece in pieces:
        quote = _LIST_MARKER_RE.sub("", piece).strip()
        text = normalize_text(_INLINE_MARKUP_RE.sub("", quote))
        if len(text) >= config.CITATION_MIN_QUOTE_CHARS:
            quotes.append(quote)
    return quotes


def _select_quotes(
    conn: sqlite3.Connection, query: str, hits: Sequence[SearchHit]
) -> list[tuple[Chunk, str]]:
    """挑出分數最高的句子，依命中名次與原文順序排列。"""
    terms = query_terms(query)
    candidates: list[tuple[float, int, Chunk, str]] = []
    for hit in hits:
        for quote in _quotes(conn, hit.chunk):
            compact = strip_punctuation(quote)
            score = hit.score * (1 + sum(term in compact for term in terms))
            # 加入順序即命中名次與原文順序。
            candidates.append((score, len(candidates), hit.chunk, quote))

    selected: list[tuple[int, Chunk, str]] = []
    seen: set[str] = set()
    for _, order, chunk, quote in sorted(candidates, key=lambda c: (-c[0], c[1])):
        key = strip_punctuation(quote)
        if key in seen:
            continue
        seen.add(key)
        selected.append((order, chunk, quote))
        if len(selected) >= config.ANSWER_MAX_SENTENCES:
            break
    return [(chunk, quote) for _, chunk, quote in sorted(selected, key=lambda s: s[0])]


def build_answer(
    conn: sqlite3.Connection, query: str, *, retriever: Retriever | None = None
) -> AnswerResult:
    """以抽取式組裝回答查詢，只讀不寫；空白或只含標點符號時拋出 ValueError。"""
    if not strip_punctuation(query):
        raise ValueError("查詢不可為空白或只含標點符號")
    if retriever is None:
        retriever = RerankingRetriever.from_connection(conn)

    hits = retriever.search(query, top_k=config.RETRIEVAL_TOP_K)
    top_score = hits[0].score if hits else 0.0
    usable = [hit for hit in hits if hit.score >= config.RETRIEVAL_MIN_SCORE]

    sentences: list[AnswerSentence] = []
    citations: list[Citation] = []
    for number, (chunk, quote) in enumerate(
        _select_quotes(conn, query, usable), start=1
    ):
        citation_id = f"c{number}"
        citations.append(
            Citation(
                id=citation_id,
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                document_title=chunk.document_title,
                section_path=chunk.section_path,
                quote=quote,
            )
        )
        sentences.append(
            AnswerSentence(
                text=_INLINE_MARKUP_RE.sub("", quote), citation_ids=[citation_id]
            )
        )
    contents = {hit.chunk.chunk_id: hit.chunk.content for hit in usable}
    sentences, citations = filter_sentences(sentences, citations, contents)

    refused = not sentences
    if refused:
        confidence = "low"
    elif top_score >= config.RETRIEVAL_HIGH_SCORE:
        confidence = "high"
    else:
        confidence = "medium"
    return AnswerResult(
        question_id=None,
        query=query,
        refused=refused,
        confidence=confidence,
        message=REFUSAL_MESSAGE if refused else "",
        sentences=sentences,
        citations=citations,
        top_score=top_score,
    )


def _dumps(value: object) -> str:
    """以保留中文的方式序列化 JSON。"""
    return json.dumps(value, ensure_ascii=False)


def ask(
    conn: sqlite3.Connection,
    query: str,
    *,
    role: str = "teacher",
    retriever: Retriever | None = None,
) -> AnswerResult:
    """回答查詢，並在單一交易中寫入提問、事件與未解問題。"""
    result = build_answer(conn, query, retriever=retriever)
    now = db.utc_now()
    with conn:
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        question_id = conn.execute(
            "INSERT INTO questions (query, confidence, refused, answer_json,"
            " citations_json, role, is_seed, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
            (
                query,
                result.confidence,
                int(result.refused),
                _dumps([s.model_dump() for s in result.sentences]),
                _dumps([c.model_dump() for c in result.citations]),
                role,
                now,
            ),
        ).lastrowid
        conn.execute(
            "INSERT INTO events (event_type, role, payload_json, is_seed, created_at)"
            " VALUES ('question_asked', ?, ?, 0, ?)",
            (role, _dumps({"question_id": question_id, "refused": result.refused}), now),
        )
        if result.refused:
            # 部分唯一索引只涵蓋 open，已結案的同題會新增一筆。
            conn.execute(
                "INSERT INTO unanswered_questions (question_id, query,"
                " normalized_query, created_at, updated_at) VALUES (?, ?, ?, ?, ?)"
                " ON CONFLICT (normalized_query) WHERE status = 'open' DO UPDATE SET"
                " ask_count = ask_count + 1, question_id = excluded.question_id,"
                " updated_at = excluded.updated_at",
                (question_id, query, strip_punctuation(query), now, now),
            )
    return result.model_copy(update={"question_id": question_id})
