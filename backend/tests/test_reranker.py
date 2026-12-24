"""重排序檢索器測試；一律使用假 scorer，不載入模型。"""

import math
from collections.abc import Sequence

import pytest

from app import config, db
from app.seed import seed
from app.services import reranker
from app.services.qa import build_answer
from app.services.reranker import RerankingRetriever
from app.services.retriever import Chunk, SearchHit


def _hit(chunk_id: int) -> SearchHit:
    """建立測試用候選。"""
    chunk = Chunk(chunk_id, 1, "測試文件", "章節", chunk_id, f"內文{chunk_id}")
    return SearchHit(chunk, 0.5)


class FixedBase:
    """回傳固定候選並記下要求的筆數。"""

    def __init__(self, hits: list[SearchHit]) -> None:
        """記下要回傳的結果。"""
        self.hits = hits
        self.requested: list[int] = []

    def search(self, query: str, top_k: int = 3) -> list[SearchHit]:
        """忽略查詢，回傳固定結果。"""
        self.requested.append(top_k)
        return self.hits[:top_k]


def test_rerank_orders_by_scorer() -> None:
    """依 scorer 分數遞減排序，同分依 chunk_id，輸入含章節路徑。"""
    seen: list[tuple[str, list[str]]] = []

    def scorer(query: str, documents: Sequence[str]) -> list[float]:
        seen.append((query, list(documents)))
        return [-1.0, 2.0, 2.0, 0.0]

    base = FixedBase([_hit(n) for n in (4, 3, 2, 1)])
    hits = RerankingRetriever(base, scorer=scorer).search("問題", top_k=3)

    assert [hit.chunk.chunk_id for hit in hits] == [2, 3, 1]
    assert seen == [("問題", [f"章節\n內文{n}" for n in (4, 3, 2, 1)])]


def test_candidates_limit() -> None:
    """只向基礎檢索器要指定筆數，預設取設定值；top_k 須為正。"""
    scorer = lambda query, documents: [0.0] * len(documents)
    base = FixedBase([_hit(n) for n in range(1, 21)])

    limited = RerankingRetriever(base, scorer=scorer, candidates=2).search("問", 5)
    default = RerankingRetriever(base, scorer=scorer).search("問", 20)

    assert base.requested == [2, config.RERANK_CANDIDATES]
    assert (len(limited), len(default)) == (2, 20)
    with pytest.raises(ValueError):
        RerankingRetriever(base, scorer=scorer).search("問", 0)


def test_default_candidates_cover_whole_corpus() -> None:
    """預設候選數不小於種子資料的分塊總數。"""
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        seed(conn)
        total = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    finally:
        conn.close()

    assert 0 < total <= config.RERANK_CANDIDATES


def test_scores_are_probabilities() -> None:
    """分數為 logit 的 sigmoid，極端值也不溢位。"""
    base = FixedBase([_hit(n) for n in (1, 2, 3)])
    retriever = RerankingRetriever(base, scorer=lambda q, d: [1000.0, 0.0, -1000.0])

    assert [hit.score for hit in retriever.search("問")] == [1.0, 0.5, 0.0]


def test_empty_candidates_skip_scorer() -> None:
    """沒有候選時不呼叫 scorer。"""

    def scorer(query: str, documents: Sequence[str]) -> list[float]:
        raise AssertionError("不應呼叫 scorer")

    assert RerankingRetriever(FixedBase([]), scorer=scorer).search("問") == []


def test_build_answer_defaults_to_reranker(monkeypatch: pytest.MonkeyPatch) -> None:
    """未傳 retriever 時經過重排序，top_score 為 logit 的 sigmoid。"""
    calls: list[str] = []

    def scorer(query: str, documents: Sequence[str]) -> list[float]:
        calls.append(query)
        return [2.0] * len(documents)

    monkeypatch.setattr(reranker, "_model_scorer", scorer)
    conn = db.connect(":memory:")
    try:
        db.init_schema(conn)
        seed(conn)
        result = build_answer(conn, "校外教學")
    finally:
        conn.close()

    assert calls == ["校外教學"]
    assert result.top_score == pytest.approx(1 / (1 + math.exp(-2.0)))
