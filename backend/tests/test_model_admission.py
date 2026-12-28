"""模型工作的請求上限與等待期限（不需模型）。"""

import os
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.services import llm, qa, reranker
from app.services.retriever import NgramBM25Retriever
from app.services.errors import UnavailableError


_REAL_FROM_CONNECTION = qa.RerankingRetriever.__dict__["from_connection"]
_QUESTION = {"query": "事假要提前幾天申請？"}
_DRAFT = {"draft_type": "parent_notice", "title": "校外教學", "points": ["集合"]}


class Call:
    """在背景執行緒執行；卡住時讓測試以逾時失敗，而不是停住整個測試。"""

    def __init__(self, func: Callable[[], object]) -> None:
        self._outcome: list[tuple[bool, object]] = []

        def run() -> None:
            try:
                self._outcome.append((True, func()))
            except BaseException as error:
                self._outcome.append((False, error))

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def done(self, timeout: float) -> bool:
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def result(self, timeout: float = 5) -> object:
        assert self.done(timeout), "逾時未完成，可能卡死"
        succeeded, value = self._outcome[0]
        if not succeeded:
            raise value
        return value


class Model:
    """立即回分的假模型。"""

    def rerank(self, query: str, documents: Sequence[str]) -> list[float]:
        return [0.0] * len(documents)


@pytest.fixture
def fake_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """以假模型取代載入，並使用獨立的載入鎖與推論名額。"""
    monkeypatch.setattr(reranker, "_load_lock", threading.Lock())
    monkeypatch.setattr(reranker, "_create_model", lambda name, cache_dir: Model())
    monkeypatch.setattr(reranker, "_inference_slots", threading.BoundedSemaphore(1))


def _score() -> list[float]:
    return reranker._model_scorer("問", ["文"])


def _assert_busy() -> None:
    with pytest.raises(UnavailableError) as caught:
        Call(_score).result()
    assert caught.value.code == "MODEL_UNAVAILABLE"
    assert caught.value.message == reranker.MODEL_BUSY_MESSAGE


def test_defaults() -> None:
    """未設定環境變數時的上限與期限。"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("RERANK_")}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    code = (
        "from app import config;"
        "print(config.RERANK_MAX_PENDING, config.RERANK_WAIT_SECONDS)"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert done.stdout.split() == ["8", "30.0"]


@pytest.mark.parametrize("lock_name", ["_load_lock", "_inference_slots"])
def test_wait_timeout_releases_admission(
    monkeypatch: pytest.MonkeyPatch, fake_model: None, lock_name: str
) -> None:
    """等不到載入鎖或推論名額時回忙碌，名額隨即歸還。"""
    monkeypatch.setattr(config, "RERANK_WAIT_SECONDS", 0.05)
    monkeypatch.setattr(config, "RERANK_MAX_PENDING", 1)
    lock = getattr(reranker, lock_name)

    lock.acquire()
    try:
        _assert_busy()
        _assert_busy()
    finally:
        lock.release()

    assert Call(_score).result() == [0.0]


def test_excess_requests_are_rejected_immediately(
    monkeypatch: pytest.MonkeyPatch, fake_model: None
) -> None:
    """超過上限時不等待；下載中的請求不受期限中斷。"""
    started, finish = threading.Event(), threading.Event()

    def slow_create(name: str, cache_dir: object) -> Model:
        started.set()
        assert finish.wait(timeout=10)
        return Model()

    monkeypatch.setattr(reranker, "_create_model", slow_create)
    monkeypatch.setattr(config, "RERANK_WAIT_SECONDS", 0.01)
    monkeypatch.setattr(config, "RERANK_MAX_PENDING", 1)

    loading = Call(_score)
    try:
        assert started.wait(timeout=5)
        # 期限調長，確認超量請求是立即拒絕而非等到逾時。
        monkeypatch.setattr(config, "RERANK_WAIT_SECONDS", 60)
        _assert_busy()
    finally:
        finish.set()
    assert loading.result() == [0.0]


def test_admission_is_returned_after_errors(
    monkeypatch: pytest.MonkeyPatch, fake_model: None
) -> None:
    """載入與推論失敗都歸還名額。"""
    monkeypatch.setattr(config, "RERANK_MAX_PENDING", 1)

    def broken(*args: object) -> None:
        raise OSError("失敗")

    with monkeypatch.context() as patch:
        patch.setattr(reranker, "_create_model", broken)
        with pytest.raises(UnavailableError):
            Call(_score).result()
    with monkeypatch.context() as patch:
        patch.setattr(Model, "rerank", broken)
        with pytest.raises(OSError):
            Call(_score).result()

    assert Call(_score).result() == [0.0]


def test_preload_waits_without_deadline(
    monkeypatch: pytest.MonkeyPatch, fake_model: None
) -> None:
    """預先下載不受期限與請求上限影響。"""
    monkeypatch.setattr(config, "RERANK_WAIT_SECONDS", 0)
    monkeypatch.setattr(config, "RERANK_MAX_PENDING", 1)
    reranker._load_lock.acquire()
    with reranker.admitted():
        loading = Call(reranker.preload)
        try:
            assert not loading.done(0.05)
        finally:
            reranker._load_lock.release()
        assert loading.result() is None


@pytest.fixture
def default_api(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, fake_model: None
) -> TestClient:
    """走預設的索引建立與評分器路徑（模型為假的）。"""
    monkeypatch.setattr(qa.RerankingRetriever, "from_connection", _REAL_FROM_CONNECTION)
    monkeypatch.setattr(config, "RETRIEVAL_MIN_SCORE", 0.4)
    monkeypatch.setattr(config, "RERANK_MAX_PENDING", 1)
    return client


@pytest.fixture
def busy_api(default_api: TestClient) -> Iterator[TestClient]:
    """唯一的名額已被佔用的 API。"""
    with reranker.admitted():
        yield default_api


def _spy_work(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """開啟假 LLM，記錄索引建立與 LLM 呼叫。"""
    calls: list[str] = []
    real = NgramBM25Retriever.from_connection

    def build(conn: sqlite3.Connection) -> NgramBM25Retriever:
        calls.append("index")
        return real(conn)

    def chat(messages: object) -> str:
        calls.append("llm")
        raise llm.LLMError("假 LLM")

    monkeypatch.setattr(NgramBM25Retriever, "from_connection", build)
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setattr(config, "LLM_MODEL", "fake")
    monkeypatch.setattr(llm, "chat", chat)
    return calls


def _counts(conn: sqlite3.Connection) -> list[int]:
    return [
        conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in db.TABLES
    ]


@pytest.mark.parametrize(
    ("path", "body"), [("/api/questions", _QUESTION), ("/api/drafts", _DRAFT)]
)
def test_busy_api_does_no_work(
    busy_api: TestClient,
    api_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    body: dict,
) -> None:
    """忙碌時回 503，不建索引、不呼叫 LLM、不寫入資料。"""
    calls = _spy_work(monkeypatch)
    before = _counts(api_conn)

    response = busy_api.post(path, json=body)

    assert response.status_code == 503
    assert response.json() == {
        "error_code": "MODEL_UNAVAILABLE",
        "message": reranker.MODEL_BUSY_MESSAGE,
    }
    assert calls == []
    assert _counts(api_conn) == before


def test_busy_search_does_no_work(
    busy_api: TestClient,
    api_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MCP 使用的段落搜尋同樣先取名額。"""
    calls = _spy_work(monkeypatch)

    with pytest.raises(UnavailableError):
        Call(lambda: qa.search_passages(None, "事假")).result()

    assert calls == []


@pytest.mark.parametrize("limit", [1, 0])
@pytest.mark.parametrize(
    ("path", "body", "status"),
    [("/api/questions", _QUESTION, 200), ("/api/drafts", _DRAFT, 201)],
)
def test_single_request_takes_one_slot(
    default_api: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    limit: int,
    path: str,
    body: dict,
    status: int,
) -> None:
    """上限 1（0 視為 1）時單一請求成功，且整個請求只計一個名額。"""
    monkeypatch.setattr(config, "RERANK_MAX_PENDING", limit)
    calls = _spy_work(monkeypatch)
    pending: list[int] = []

    def rerank(self: Model, query: str, documents: Sequence[str]) -> list[float]:
        pending.append(reranker._pending)
        return [1.0] * len(documents)

    monkeypatch.setattr(Model, "rerank", rerank)

    # 連續兩次，確認名額有歸還。
    for _ in range(2):
        assert default_api.post(path, json=body).status_code == status

    assert {"index", "llm"} <= set(calls)
    assert set(pending) == {1}
    assert reranker._pending == 0
