"""評估腳本測試；標記 model 的項目需要本機已快取重排序模型。"""

import math
import statistics
import sys
from pathlib import Path

import pytest

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"
sys.path.insert(0, str(EVAL_DIR))

import run_eval  # noqa: E402

from app import config  # noqa: E402
from app.services.retriever import Chunk, SearchHit  # noqa: E402


def _model_cached() -> bool:
    """模型快取目錄中是否已有重排序模型的權重。"""
    repo = "models--" + config.RERANK_MODEL.replace("/", "--")
    return any((config.MODEL_CACHE_DIR / repo / "snapshots").glob("*/**/*.onnx"))


needs_model = pytest.mark.skipif(
    not _model_cached(),
    reason="模型快取中沒有重排序模型；先執行 run_eval.py 下載，"
    "或以 FIELD_COPILOT_MODEL_DIR 指定快取目錄",
)


@pytest.fixture(scope="module")
def report() -> run_eval.EvalReport:
    """整個模組共用一次評估結果。"""
    return run_eval.evaluate()


@pytest.mark.model
@needs_model
def test_thresholds_match_calibration() -> None:
    """設定檔門檻等於校準集算出的建議值。"""
    assert run_eval.suggest_thresholds() == (
        config.RETRIEVAL_MIN_SCORE,
        config.RETRIEVAL_HIGH_SCORE,
    )


@pytest.mark.model
@needs_model
def test_gates_pass(report: run_eval.EvalReport) -> None:
    """三項驗收門檻全部達標。"""
    assert report.passed, [gate for gate in report.gates if not gate.passed]


@pytest.mark.model
@needs_model
def test_results_file_is_reproducible(report: run_eval.EvalReport) -> None:
    """已提交的報告與重新產生的內容逐字相同。"""
    committed = (EVAL_DIR / "results.md").read_text(encoding="utf-8")
    assert run_eval.render_report(report) == committed


def test_zero_citations_fails_gate() -> None:
    """沒有任何引文配對時，引文有效率視為未達標。"""
    outcome = run_eval.QuestionOutcome(
        id="x",
        query="測試",
        answerable=True,
        top_score=0.0,
        refused=True,
        confidence="low",
        recall=1.0,
        grounded=0.0,
        valid_pairs=0,
        total_pairs=0,
    )
    empty = run_eval.EvalReport(
        min_score=0.1,
        high_score=0.2,
        calibrated_min=0.1,
        calibrated_high=0.2,
        dataset_sha256="",
        outcomes=(outcome,),
        hard=(),
    )

    gates = {gate.name: gate for gate in empty.gates}

    assert not gates["引文有效率"].passed
    assert not empty.passed


def _fake_calibration(
    monkeypatch: pytest.MonkeyPatch,
    answerable: list[float],
    unanswerable: list[float],
) -> None:
    """以指定分數取代校準集與檢索器。"""
    scores = {f"可答{i}": value for i, value in enumerate(answerable)}
    scores |= {f"不可答{i}": value for i, value in enumerate(unanswerable)}
    items = [{"query": q, "answerable": not q.startswith("不")} for q in scores]
    chunk = Chunk(1, 1, "測試文件", "章節", 1, "內文")

    class FakeRetriever:
        """依查詢回傳預設分數。"""

        def search(self, query: str, top_k: int = 3) -> list[SearchHit]:
            return [SearchHit(chunk, scores[query])]

    monkeypatch.setattr(
        run_eval.RerankingRetriever,
        "from_connection",
        lambda conn: FakeRetriever(),
    )
    monkeypatch.setattr(run_eval, "_load", lambda name: items)


def test_suggest_thresholds_bounds(monkeypatch: pytest.MonkeyPatch) -> None:
    """正常值符合公式；無法滿足 u < MIN < HIGH < 1 時拋出 ValueError。"""
    answerable, highest = [0.6, 0.8, 0.9], 0.2
    logit = math.log(highest / (1 - highest)) + config.RERANK_LOGIT_MARGIN
    minimum = round(1 / (1 + math.exp(-logit)), 3)
    high = round(max(statistics.median(answerable), minimum + 0.001), 3)

    _fake_calibration(monkeypatch, answerable, [0.1, highest])
    assert run_eval.suggest_thresholds() == (minimum, high)

    for unsatisfiable in (0.0, 1 - 1e-6):
        _fake_calibration(monkeypatch, answerable, [unsatisfiable])
        with pytest.raises(ValueError):
            run_eval.suggest_thresholds()
