"""檢索服務。

職責：定義 Retriever Protocol，實作字元 1／2／3-gram 與 BM25 混合檢索。
規格章節：第 5.2 節
實作里程碑：M1
"""

import math
import re
import sqlite3
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol

from app.services.text import char_ngrams

# 只收通用功能詞，不放業務詞彙。
_QUESTION_WORDS = (
    "請問",
    "什麼時候",
    "什麼",
    "多少",
    "如何",
    "怎麼辦",
    "怎麼",
    "哪些",
    "哪個",
    "幾天",
    "多久",
    "可以",
    "需要",
    "嗎",
    "呢",
    "要",
    "的",
)
# 單次掃描、長詞優先。
_QUESTION_PATTERN = re.compile(
    "|".join(map(re.escape, sorted(_QUESTION_WORDS, key=len, reverse=True)))
)
# 單字評分略過的通用功能字（查詢與索引皆略過），不放業務詞彙。
_FUNCTION_CHARS = frozenset("的一是在有和就不人都個上也到說要會著看好這以及可能了嗎呢")


@dataclass(frozen=True)
class Chunk:
    """一個可檢索的文件分塊。"""

    chunk_id: int
    document_id: int
    document_title: str
    section_path: str
    chunk_index: int
    content: str


@dataclass(frozen=True)
class SearchHit:
    """一筆檢索結果，分數介於 0 與 1。"""

    chunk: Chunk
    score: float


class Retriever(Protocol):
    """檢索器介面。"""

    def search(self, query: str, top_k: int = 3) -> list[SearchHit]:
        """回傳與查詢最相關的分塊。"""
        ...


def _segments(text: str) -> list[str]:
    """NFKC、轉小寫、逐行移除空白，再以標點為界切成片段。"""
    segments: list[str] = []
    for line in unicodedata.normalize("NFKC", text).lower().splitlines():
        compact = "".join(line.split())
        spaced = "".join(char if char.isalnum() else " " for char in compact)
        segments.extend(spaced.split())
    return segments


def _segment_ngrams(segments: Iterable[str], n: int) -> list[str]:
    """在各片段內取 n-gram，不跨片段；單字另略過功能字。"""
    grams = [gram for segment in segments for gram in char_ngrams(segment, n)]
    if n == 1:
        return [gram for gram in grams if gram not in _FUNCTION_CHARS]
    return grams


def _query_segments(query: str) -> list[str]:
    """查詢的片段清單，疑問詞已移除。"""
    # 在疑問詞處切開，避免前後文字黏成假 n-gram。
    return [
        part
        for segment in _segments(query)
        for part in _QUESTION_PATTERN.split(segment)
    ]


def query_terms(query: str) -> set[str]:
    """查詢移除疑問詞後的 2-gram 與 3-gram 聯集。"""
    segments = _query_segments(query)
    return set(_segment_ngrams(segments, 2)) | set(_segment_ngrams(segments, 3))


class _NgramIndex:
    """單一 n 的 BM25 索引，統計值在建構時算好。"""

    def __init__(
        self, documents: Sequence[list[str]], n: int, *, k1: float, b: float
    ) -> None:
        """由各分塊的片段清單建立詞頻、文件頻率與長度正規化值。"""
        self._k1 = k1
        self._frequencies = [
            Counter(_segment_ngrams(segments, n)) for segments in documents
        ]
        self._document_frequency = Counter(
            gram for counts in self._frequencies for gram in counts
        )
        lengths = [counts.total() for counts in self._frequencies]
        average = sum(lengths) / len(lengths) if lengths else 0.0
        self._length_norms = [
            k1 * (1 - b + b * length / average) if average else k1
            for length in lengths
        ]

    def scores(self, terms: Sequence[str]) -> list[float]:
        """各分塊的 BM25 分數除以理論上限；沒有查詢詞時全為 0。"""
        size = len(self._frequencies)
        # 語料中沒有的詞（df = 0）也計入上限，讓無關問題得低分。
        idf = {
            term: math.log(
                1
                + (size - self._document_frequency[term] + 0.5)
                / (self._document_frequency[term] + 0.5)
            )
            for term in terms
        }
        ceiling = math.fsum(idf[term] * (self._k1 + 1) for term in terms)
        if not ceiling:
            return [0.0] * size
        return [
            math.fsum(
                idf[term] * counts[term] * (self._k1 + 1) / (counts[term] + norm)
                for term in terms
                if counts[term]
            )
            / ceiling
            for counts, norm in zip(self._frequencies, self._length_norms)
        ]


class NgramBM25Retriever:
    """純記憶體的字元 1／2／3-gram BM25 混合檢索器。"""

    def __init__(
        self,
        chunks: Sequence[Chunk],
        *,
        k1: float = 1.2,
        b: float = 0.5,
        weights: tuple[float, float, float] = (0.3, 0.5, 0.2),
    ) -> None:
        """以章節路徑加內文建立索引；weights 依序為 1、2、3-gram 權重。"""
        self._chunks = tuple(chunks)
        self._weights = weights
        documents = [
            _segments(f"{chunk.section_path}\n{chunk.content}")
            for chunk in self._chunks
        ]
        self._unigrams = _NgramIndex(documents, 1, k1=k1, b=b)
        self._bigrams = _NgramIndex(documents, 2, k1=k1, b=b)
        self._trigrams = _NgramIndex(documents, 3, k1=k1, b=b)

    @classmethod
    def from_connection(cls, conn: sqlite3.Connection) -> "NgramBM25Retriever":
        """載入未封存文件的所有分塊，依分塊 id 排序建立索引。"""
        rows = conn.execute(
            "SELECT c.id, c.document_id, d.title, c.section_path, c.chunk_index,"
            " c.content FROM chunks c JOIN documents d ON d.id = c.document_id"
            " WHERE d.status <> 'archived' ORDER BY c.id"
        )
        return cls([Chunk(*row) for row in rows])

    def search(self, query: str, top_k: int = 3) -> list[SearchHit]:
        """回傳分數大於 0 的前 top_k 筆，依分數遞減、chunk_id 遞增。"""
        if top_k < 1:
            raise ValueError("top_k 必須大於或等於 1")
        # 排序讓結果不受 PYTHONHASHSEED 影響。
        terms = sorted(query_terms(query))
        characters = sorted(set(_segment_ngrams(_query_segments(query), 1)))
        unigram_scores = self._unigrams.scores(characters)
        bigram_scores = self._bigrams.scores([t for t in terms if len(t) == 2])
        trigram_scores = self._trigrams.scores([t for t in terms if len(t) == 3])
        unigram_weight, bigram_weight, trigram_weight = self._weights

        hits: list[SearchHit] = []
        for chunk, unigram, bigram, trigram in zip(
            self._chunks, unigram_scores, bigram_scores, trigram_scores
        ):
            score = round(
                math.fsum(
                    (
                        unigram_weight * unigram,
                        bigram_weight * bigram,
                        trigram_weight * trigram,
                    )
                ),
                10,
            )
            if score > 0:
                hits.append(SearchHit(chunk, score))
        hits.sort(key=lambda hit: (-hit.score, hit.chunk.chunk_id))
        return hits[:top_k]
