"""重排序服務。

職責：以字面檢索取候選分塊，再用本機 cross-encoder 重新評分排序。
規格章節：第 5.2 節
實作里程碑：M1
"""

import math
import sqlite3
from collections.abc import Callable, Sequence
from functools import lru_cache
from pathlib import Path

from app import config
from app.services.retriever import NgramBM25Retriever, Retriever, SearchHit

# 輸入查詢與候選文字，回傳同順序的 logit。
Scorer = Callable[[str, Sequence[str]], Sequence[float]]


@lru_cache(maxsize=None)
def _load_model(name: str, cache_dir: Path):
    """載入模型（快取中沒有時會下載），同一行程只載入一次。"""
    # 延遲匯入：匯入本模組時不載入推論套件與模型。
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(model_name=name, cache_dir=str(cache_dir))


def _model_scorer(query: str, documents: Sequence[str]) -> list[float]:
    """預設評分器：本機重排序模型。"""
    model = _load_model(config.RERANK_MODEL, config.MODEL_CACHE_DIR)
    return list(model.rerank(query, documents))


def _sigmoid(logit: float) -> float:
    """將 logit 轉為 0 到 1 的分數，避免指數溢位。"""
    if logit >= 0:
        return 1 / (1 + math.exp(-logit))
    odds = math.exp(logit)
    return odds / (1 + odds)


class RerankingRetriever:
    """在基礎檢索器之上做重排序。"""

    def __init__(
        self,
        base: Retriever,
        *,
        scorer: Scorer | None = None,
        candidates: int | None = None,
    ) -> None:
        """scorer 與 candidates 未指定時用本機模型與設定值。"""
        self._base = base
        self._scorer = scorer or _model_scorer
        self._candidates = (
            config.RERANK_CANDIDATES if candidates is None else candidates
        )

    @classmethod
    def from_connection(cls, conn: sqlite3.Connection) -> "RerankingRetriever":
        """以字面檢索器為基礎建立。"""
        return cls(NgramBM25Retriever.from_connection(conn))

    def search(self, query: str, top_k: int = 3) -> list[SearchHit]:
        """重排候選後回傳前 top_k 筆，依分數遞減、chunk_id 遞增。"""
        if top_k < 1:
            raise ValueError("top_k 必須大於或等於 1")
        candidates = self._base.search(query, self._candidates)
        if not candidates:
            return []
        logits = self._scorer(
            query,
            [f"{hit.chunk.section_path}\n{hit.chunk.content}" for hit in candidates],
        )
        hits = [
            SearchHit(candidate.chunk, _sigmoid(float(logit)))
            for candidate, logit in zip(candidates, logits, strict=True)
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.chunk.chunk_id))
        return hits[:top_k]
