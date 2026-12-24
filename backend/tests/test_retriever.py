"""字元 n-gram BM25 檢索器測試。"""

import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import db
from app.services.kb import insert_document
from app.services.retriever import Chunk, NgramBM25Retriever, query_terms


def _chunk(chunk_id: int, section_path: str, content: str) -> Chunk:
    """建立測試用分塊。"""
    return Chunk(chunk_id, 1, "測試文件", section_path, chunk_id, content)


CHUNKS = [
    _chunk(1, "校外教學 > 申請時程", "辦理校外教學應於活動日前 21 天提出申請。"),
    _chunk(2, "經費核銷 > 憑證", "遺失收據時，應填寫支出證明單。"),
    _chunk(3, "經費核銷 > 期限", "活動結束後兩週內完成核銷。"),
    _chunk(4, "家長通知 > 格式", "通知內容應包含日期、地點與聯絡窗口。"),
    _chunk(5, "請假規則 > 調課", "教師請假前應先完成調代課安排。"),
    _chunk(6, "會議紀錄 > 追蹤", "決議事項需列出負責人與完成期限。"),
    _chunk(7, "校外教學 > 應備文件", "檢附名冊、行程表與家長同意書。"),
    _chunk(8, "其他 > 保存", "由承辦人員歸檔保存。"),
]


# 關閉單字評分，用來單獨驗證 2／3-gram 的切分行為。
NO_UNIGRAM = (0.0, 0.7, 0.3)


@pytest.fixture
def retriever() -> NgramBM25Retriever:
    """以八個自擬分塊建立檢索器。"""
    return NgramBM25Retriever(CHUNKS)


@pytest.mark.parametrize(
    ("query", "expected_id"),
    [
        ("校外教學幾天前要申請？", 1),
        ("收據遺失要填什麼？", 2),
        ("核銷期限是多久", 3),
        ("請假的時候如何調課", 5),
        ("２１天", 1),
        ("應備文件", 7),
    ],
)
def test_finds_relevant_chunk(
    retriever: NgramBM25Retriever, query: str, expected_id: int
) -> None:
    """第一筆結果是正確分塊。"""
    assert retriever.search(query)[0].chunk.chunk_id == expected_id


@pytest.mark.parametrize("query", ["火星", "的了嗎", "", "  ，。 ", "請問怎麼辦？"])
def test_unrelated_or_empty_query_returns_nothing(
    retriever: NgramBM25Retriever, query: str
) -> None:
    """沒有共同非功能字、空白或只剩疑問詞與功能字的查詢回傳空清單。"""
    assert retriever.search(query) == []


def test_empty_corpus_returns_nothing() -> None:
    """空語料回傳空清單。"""
    assert NgramBM25Retriever([]).search("收據") == []


def test_scores_are_between_zero_and_one(retriever: NgramBM25Retriever) -> None:
    """分數介於 0 與 1，且依分數遞減。"""
    queries = [chunk.content for chunk in CHUNKS] + ["收據 收據 收據"]
    for query in queries:
        scores = [hit.score for hit in retriever.search(query, top_k=len(CHUNKS))]
        assert scores
        assert all(0 < score <= 1 for score in scores)
        assert scores == sorted(scores, reverse=True)


def test_unknown_terms_lower_the_score(retriever: NgramBM25Retriever) -> None:
    """語料沒有的詞計入上限，分數因此降低。"""
    plain = retriever.search("行程表")[0].score
    diluted = retriever.search("行程表與火星基地氧氣存量")[0].score

    assert plain > diluted > 0


def test_ties_are_ordered_by_chunk_id() -> None:
    """同分時依 chunk_id 遞增，與輸入順序無關。"""
    chunks = [_chunk(i, "甲 > 乙", "遺失收據。") for i in (3, 1, 2)]

    hits = NgramBM25Retriever(chunks).search("收據")

    assert len({hit.score for hit in hits}) == 1
    assert [hit.chunk.chunk_id for hit in hits] == [1, 2, 3]


def test_section_title_does_not_merge_with_content() -> None:
    """章節路徑與內文不黏成 n-gram。"""
    retriever = NgramBM25Retriever(
        [_chunk(1, "甲 > 申請", "時程如下")], weights=NO_UNIGRAM
    )

    assert retriever.search("請時") == []
    assert retriever.search("申請")
    assert retriever.search("時程")


def test_top_k_limits_results() -> None:
    """最多回傳 top_k 筆，預設 3；top_k 小於 1 拋出 ValueError。"""
    retriever = NgramBM25Retriever([_chunk(i, "甲", "收據") for i in range(5)])

    assert len(retriever.search("收據")) == 3
    assert len(retriever.search("收據", top_k=1)) == 1
    assert len(retriever.search("收據", top_k=10)) == 5
    for query in ("收據", ""):
        with pytest.raises(ValueError):
            retriever.search(query, top_k=0)


def test_ngrams_do_not_cross_punctuation() -> None:
    """標點與換行是片段邊界，一般空白不是。"""
    retriever = NgramBM25Retriever(
        [_chunk(1, "甲", "收據，遺失\n填寫 表單")], weights=NO_UNIGRAM
    )

    assert retriever.search("據遺") == []
    assert retriever.search("失填") == []
    assert retriever.search("寫表")
    assert query_terms("收據，遺失") == {"收據", "遺失"}


def test_question_words_are_removed_from_query_only() -> None:
    """查詢移除疑問詞且不黏接前後字，索引文字保留原樣。"""
    assert query_terms("收據的遺失") == {"收據", "遺失"}
    assert query_terms("請問什麼時候") == set()
    assert query_terms("什 麼時候收件") == {"收件"}

    retriever = NgramBM25Retriever(
        [_chunk(1, "甲", "收據的正本")], weights=NO_UNIGRAM
    )

    assert retriever.search("據正") == []
    assert retriever._bigrams._document_frequency["的正"] == 1


def test_unigram_matches_single_shared_char() -> None:
    """只有單一字相同的口語問法也能命中。"""
    retriever = NgramBM25Retriever(
        [
            _chunk(1, "甲 > 交通", "計程車資須附收據。"),
            _chunk(2, "甲 > 其他", "承辦人員歸檔。"),
        ]
    )

    hits = retriever.search("車錢")

    assert [hit.chunk.chunk_id for hit in hits] == [1]
    assert 0 < hits[0].score <= 1


def test_function_characters_are_ignored() -> None:
    """功能字在查詢與索引的單字評分中都略過。"""
    plain = NgramBM25Retriever(
        [_chunk(1, "甲", "車資"), _chunk(2, "乙", "歸檔")], weights=(1.0, 0.0, 0.0)
    )
    padded = NgramBM25Retriever(
        [_chunk(1, "甲", "車資的了嗎"), _chunk(2, "乙", "歸檔")],
        weights=(1.0, 0.0, 0.0),
    )

    assert padded.search("的了嗎") == []
    # 功能字不影響分塊長度，也不計入查詢的理論上限。
    assert padded.search("車的了")[0].score == plain.search("車")[0].score


def test_scores_match_hand_computation() -> None:
    """兩個分塊的小語料，分數與手算結果一致。"""
    retriever = NgramBM25Retriever(
        [_chunk(1, "甲", "車資車"), _chunk(2, "甲", "歸檔")]
    )

    # 單字：分塊 1 長度 4、平均 3.5，長度正規化值 1.2 * (0.5 + 0.5 * 4 / 3.5)。
    norm = 9 / 7
    # 查詢詞的 df 皆為 1，idf 相同，可與理論上限約分。
    unigram = (2 / (2 + norm) + 1 / (1 + norm)) / 2
    bigram = 1 / (1 + 1.4)
    trigram = 1 / (1 + 1.8)

    hits = retriever.search("車資車")

    assert [hit.chunk.chunk_id for hit in hits] == [1]
    assert hits[0].score == pytest.approx(0.3 * unigram + 0.5 * bigram + 0.2 * trigram)

    # 「錢」與「車錢」的 df = 0，仍計入分母。
    known, unknown = math.log(2), math.log(6)
    unigram = known * (2 / (2 + norm)) / (known + unknown)

    assert retriever.search("車錢")[0].score == pytest.approx(0.3 * unigram)


def test_scores_do_not_depend_on_hash_seed() -> None:
    """不同 PYTHONHASHSEED 下結果完全一致。"""
    code = (
        "from app.services.retriever import Chunk, NgramBM25Retriever as R;"
        "r = R([Chunk(i, 1, '甲', '甲', i, '遺失收據時應填寫支出證明單'[i:]) "
        "for i in range(5)]);"
        "print([(h.chunk.chunk_id, h.score) for h in r.search('遺失收據填寫支出證明')])"
    )
    backend = Path(__file__).resolve().parents[1]
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code],
            env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(backend)},
            capture_output=True,
            check=True,
            text=True,
        ).stdout
        for seed in ("0", "1", "2")
    }

    assert len(outputs) == 1


def test_from_connection_skips_archived_documents() -> None:
    """只載入未封存文件的分塊；待更新文件仍可檢索。"""
    conn = db.connect(":memory:")
    db.init_schema(conn)
    for title, status in (("甲", "active"), ("乙", "archived"), ("丙", "needs_update")):
        insert_document(
            conn,
            title=title,
            category="測試",
            published_date="2026-01-01",
            owner_role="主任",
            content="遺失收據時應填寫支出證明單。",
            status=status,
        )

    hits = NgramBM25Retriever.from_connection(conn).search("收據", top_k=10)

    assert [hit.chunk.document_title for hit in hits] == ["甲", "丙"]
    conn.close()
