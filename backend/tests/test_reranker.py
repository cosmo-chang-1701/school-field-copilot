"""重排序檢索器測試；一律使用假 scorer，不載入模型。"""

import math
import threading
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import config, db, download_model
from app.seed import seed
from app.services import reranker
from app.services.errors import UnavailableError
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


@pytest.fixture
def empty_model_cache() -> Iterator[None]:
    """前後清空模型快取，避免假模型外流到其他測試。"""
    reranker._create_model.cache_clear()
    yield
    reranker._create_model.cache_clear()


def _fake_encoder(monkeypatch: pytest.MonkeyPatch, factory: type) -> None:
    """以假類別取代 fastembed 的模型類別；版本固定的行為另見 test_pinning。"""
    from fastembed.rerank import cross_encoder

    monkeypatch.setattr(config, "RERANK_REVISION", "")
    monkeypatch.setattr(cross_encoder, "TextCrossEncoder", factory)


def test_concurrent_first_scoring_loads_model_once(
    monkeypatch: pytest.MonkeyPatch, empty_model_cache: None
) -> None:
    """多執行緒同時首次評分時，模型只建構一次。"""
    built: list[str] = []

    class SlowModel:
        def __init__(self, model_name: str, cache_dir: str) -> None:
            built.append(model_name)
            time.sleep(0.05)

        def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
            return [0.0] * len(documents)

    _fake_encoder(monkeypatch, SlowModel)
    barrier = threading.Barrier(8)

    def score(_: int) -> list[float]:
        barrier.wait(timeout=5)
        return reranker._model_scorer("問", ["文"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(score, range(8)))

    assert built == [config.RERANK_MODEL]
    assert results == [[0.0]] * 8


def test_inference_concurrency_is_limited(
    monkeypatch: pytest.MonkeyPatch, empty_model_cache: None
) -> None:
    """同時進行的推論不超過 semaphore 上限。"""
    lock = threading.Lock()
    running = 0
    peak = 0

    class CountingModel:
        def __init__(self, model_name: str, cache_dir: str) -> None:
            pass

        def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
            nonlocal running, peak
            with lock:
                running += 1
                peak = max(peak, running)
            time.sleep(0.02)
            with lock:
                running -= 1
            return [0.0]

    _fake_encoder(monkeypatch, CountingModel)
    monkeypatch.setattr(reranker, "_inference_slots", threading.BoundedSemaphore(2))

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: reranker._model_scorer("問", ["文"]), range(8)))

    assert peak == 2


def test_load_failure_is_unavailable_and_retried(
    monkeypatch: pytest.MonkeyPatch,
    empty_model_cache: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """載入失敗拋 UnavailableError、訊息不含路徑，之後可重試。"""
    attempts: list[str] = []

    class BrokenModel:
        def __init__(self, model_name: str, cache_dir: str) -> None:
            attempts.append(cache_dir)
            raise OSError(f"無法讀取 {cache_dir}")

    _fake_encoder(monkeypatch, BrokenModel)

    for _ in range(2):
        with pytest.raises(UnavailableError) as caught:
            reranker._model_scorer("問", ["文"])
        assert caught.value.code == "MODEL_UNAVAILABLE"
        assert str(config.MODEL_CACHE_DIR) not in caught.value.message

    assert len(attempts) == 2
    assert "重排序模型載入失敗" in caplog.text


def test_inference_error_is_not_wrapped(
    monkeypatch: pytest.MonkeyPatch, empty_model_cache: None
) -> None:
    """推論錯誤原樣拋出，且不佔住名額。"""

    class FailingModel:
        def __init__(self, model_name: str, cache_dir: str) -> None:
            pass

        def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
            raise RuntimeError("推論失敗")

    _fake_encoder(monkeypatch, FailingModel)
    monkeypatch.setattr(reranker, "_inference_slots", threading.BoundedSemaphore(1))

    for _ in range(2):
        with pytest.raises(RuntimeError):
            reranker._model_scorer("問", ["文"])


@pytest.mark.parametrize(("failing", "expected"), [(False, 0), (True, 1)])
def test_download_model_exit_code(
    monkeypatch: pytest.MonkeyPatch,
    empty_model_cache: None,
    failing: bool,
    expected: int,
) -> None:
    """預先下載指令成功回 0、載入失敗回 1。"""

    class Model:
        def __init__(self, model_name: str, cache_dir: str) -> None:
            if failing:
                raise OSError("下載失敗")

    _fake_encoder(monkeypatch, Model)

    assert download_model.main() == expected
