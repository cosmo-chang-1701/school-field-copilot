"""檢索與引文評估。

用法：
    python backend/eval/run_eval.py                 執行評估並寫入 results.md
    python backend/eval/run_eval.py --output PATH   改寫到指定位置
    python backend/eval/run_eval.py --calibrate     只印出依校準集建議的門檻
"""

import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
# 確保載入同一份工作目錄的 app。
sys.path.insert(0, str(EVAL_DIR.parent))

import argparse  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sqlite3  # noqa: E402
import statistics  # noqa: E402
import tempfile  # noqa: E402
import unicodedata  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from contextlib import contextmanager  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from importlib.metadata import version  # noqa: E402

from app import config, db  # noqa: E402
from app.models import AnswerResult  # noqa: E402
from app.seed import seed  # noqa: E402
from app.seed_data import DOCUMENTS  # noqa: E402
from app.services import llm  # noqa: E402
from app.services.qa import ask, build_answer, verify_sentence  # noqa: E402
from app.services.reranker import RerankingRetriever  # noqa: E402
from app.services.retriever import SearchHit  # noqa: E402

RECALL_TOP_K = 3
MIN_RECALL = 0.85
MIN_CITATION_VALIDITY = 1.0
# 已取消的作答率內部門檻，只用於報告說明，不參與任何 gate。
FORMER_MIN_ANSWER_RATE = 0.75
# 取 logit 前的分數夾限，避免 0 或 1 造成無限大。
SCORE_EPSILON = 1e-9
# 寫進報告、由 tests/test_eval_report.py 與 config 預設值比對的設定。
REPORTED_SETTINGS = (
    "RETRIEVAL_TOP_K",
    "RERANK_CANDIDATES",
    "RERANK_LOGIT_MARGIN",
    "ANSWER_MAX_SENTENCES",
    "CHUNK_MAX_CHARS",
    "CHUNK_OVERLAP_CHARS",
    "CITATION_MIN_QUOTE_CHARS",
    "CITATION_NGRAM_MIN_COVERAGE",
)


class LLMEnabledError(RuntimeError):
    """評估只量測抽取式回答，開啟 LLM 時拒絕執行。"""


@dataclass(frozen=True)
class QuestionOutcome:
    """單題結果；recall 與 grounded 只有可答題才有值。"""

    id: str
    query: str
    answerable: bool
    top_score: float
    refused: bool
    confidence: str
    recall: float | None
    grounded: float | None
    valid_pairs: int
    total_pairs: int


@dataclass(frozen=True)
class Metrics:
    """一組題目的彙總指標。"""

    recall: float
    answered: int
    answerable: int
    refused: int
    unanswerable: int

    @property
    def answer_rate(self) -> float:
        """可答題中未拒答的比例。"""
        return self.answered / self.answerable if self.answerable else 0.0


@dataclass(frozen=True)
class Gate:
    """一項驗收門檻的結果。"""

    name: str
    value: str
    threshold: str
    passed: bool


@dataclass(frozen=True)
class EvalReport:
    """一次評估的全部結果。"""

    min_score: float
    high_score: float
    calibrated_min: float
    calibrated_high: float
    dataset_sha256: str
    outcomes: tuple[QuestionOutcome, ...]
    hard: tuple[QuestionOutcome, ...]
    # dataset.json 以外的輸入指紋：（名稱, SHA-256）。
    input_sha256: tuple[tuple[str, str], ...] = ()

    @property
    def calibration_text(self) -> str:
        """目前門檻與校準建議值的比對文字。"""
        current = (self.min_score, self.high_score)
        suggested = (self.calibrated_min, self.calibrated_high)
        status = "一致" if current == suggested else "不一致"
        return (
            f"校準建議值 MIN={self.calibrated_min}、HIGH={self.calibrated_high}；"
            f"目前門檻與校準結果{status}"
        )

    @property
    def metrics(self) -> Metrics:
        """評估集指標。"""
        return _summarize(self.outcomes)

    @property
    def hard_metrics(self) -> Metrics:
        """困難題指標。"""
        return _summarize(self.hard)

    @property
    def valid_pairs(self) -> int:
        """有效的（句子, 引文）配對數。"""
        return sum(o.valid_pairs for o in self.outcomes)

    @property
    def total_pairs(self) -> int:
        """全部（句子, 引文）配對數。"""
        return sum(o.total_pairs for o in self.outcomes)

    @property
    def grounded_rate(self) -> float:
        """可答題引文涵蓋 evidence 比例的平均。"""
        return _mean([o.grounded for o in self.outcomes if o.grounded is not None])

    @property
    def gates(self) -> tuple[Gate, ...]:
        """三項驗收門檻。"""
        m = self.metrics
        validity = self.valid_pairs / self.total_pairs if self.total_pairs else 0.0
        return (
            Gate(
                "Recall@3",
                f"{m.recall:.3f}",
                f">= {MIN_RECALL}",
                m.recall >= MIN_RECALL,
            ),
            Gate(
                "引文有效率",
                f"{validity:.1%}（{self.valid_pairs}/{self.total_pairs}）",
                f"{MIN_CITATION_VALIDITY:.0%}",
                self.total_pairs > 0 and validity >= MIN_CITATION_VALIDITY,
            ),
            Gate(
                "拒答正確率",
                f"{m.refused}/{m.unanswerable}",
                f"{m.unanswerable}/{m.unanswerable}",
                m.unanswerable > 0 and m.refused == m.unanswerable,
            ),
        )

    @property
    def answer_rate_text(self) -> str:
        """可答題作答率的顯示文字；只報告，不設門檻。"""
        m = self.metrics
        return f"{m.answer_rate:.3f}（{m.answered}/{m.answerable}）"

    @property
    def passed(self) -> bool:
        """是否全部達標。"""
        return all(gate.passed for gate in self.gates)


def _mean(values: list[float]) -> float:
    """平均值；沒有資料時為 0。"""
    return sum(values) / len(values) if values else 0.0


def _summarize(outcomes: tuple[QuestionOutcome, ...]) -> Metrics:
    """彙總一組題目。"""
    answerable = [o for o in outcomes if o.answerable]
    unanswerable = [o for o in outcomes if not o.answerable]
    return Metrics(
        recall=_mean([o.recall for o in answerable if o.recall is not None]),
        answered=sum(not o.refused for o in answerable),
        answerable=len(answerable),
        refused=sum(o.refused for o in unanswerable),
        unanswerable=len(unanswerable),
    )


def _load(name: str) -> list[dict]:
    """讀取題目檔。"""
    return json.loads((EVAL_DIR / name).read_text(encoding="utf-8"))


def _normalize(text: str) -> str:
    """NFKC 與空白正規化；刻意不共用受測程式的實作。"""
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _sha256(data: bytes) -> str:
    """換行正規化後的 SHA-256，不受 checkout 的換行格式影響。"""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def input_fingerprints() -> dict[str, str]:
    """影響評估結果的輸入檔與種子文件的 SHA-256。"""
    fingerprints = {
        name: _sha256((EVAL_DIR / name).read_bytes())
        for name in ("dataset.json", "calibration.json", "hard.json")
    }
    # 只有標題與內文會影響分塊與檢索；順序決定分塊 id（同分時的排序）。
    documents = json.dumps(
        [
            [doc[key].replace("\r\n", "\n") for key in ("title", "content")]
            for doc in DOCUMENTS
        ],
        ensure_ascii=False,
    )
    fingerprints["seed_data.DOCUMENTS"] = _sha256(documents.encode("utf-8"))
    return fingerprints


@contextmanager
def _seeded_database() -> Iterator[sqlite3.Connection]:
    """在暫存目錄建立含種子資料的資料庫。"""
    with tempfile.TemporaryDirectory() as directory:
        conn = db.connect(Path(directory) / "eval.db")
        try:
            db.init_schema(conn)
            seed(conn)
            yield conn
        finally:
            conn.close()


def _coverage(evidence: list[dict], sources: list[tuple[str, str]]) -> float:
    """evidence 出現在（文件標題, 內文）清單中的比例。"""
    found = [
        any(
            title == item["document_title"]
            and _normalize(item["quote"]) in _normalize(text)
            for title, text in sources
        )
        for item in evidence
    ]
    return _mean([float(value) for value in found])


def _count_pairs(conn: sqlite3.Connection, result: AnswerResult) -> tuple[int, int]:
    """回傳（有效配對數, 全部配對數），原文由資料庫重讀。"""
    citations = {citation.id: citation for citation in result.citations}
    valid = total = 0
    for sentence in result.sentences:
        cited = [citations[cid] for cid in sentence.citation_ids if cid in citations]
        supported = verify_sentence(sentence.text, [c.quote for c in cited])
        # 沒有任何引文的句子也算一個無效配對。
        total += max(len(sentence.citation_ids), 1)
        for citation in cited:
            row = conn.execute(
                "SELECT content FROM chunks WHERE id = ?", (citation.chunk_id,)
            ).fetchone()
            quote = _normalize(citation.quote)
            if supported and row and quote and quote in _normalize(row["content"]):
                valid += 1
    return valid, total


def _outcome(
    conn: sqlite3.Connection,
    item: dict,
    hits: list[SearchHit],
    result: AnswerResult,
) -> QuestionOutcome:
    """由檢索結果與回答算出單題指標。"""
    recall = grounded = None
    if item["answerable"]:
        recall = _coverage(
            item["evidence"],
            [(hit.chunk.document_title, hit.chunk.content) for hit in hits],
        )
        grounded = _coverage(
            item["evidence"],
            [(c.document_title, c.quote) for c in result.citations],
        )
    valid, total = _count_pairs(conn, result)
    return QuestionOutcome(
        id=item["id"],
        query=item["query"],
        answerable=item["answerable"],
        top_score=result.top_score,
        refused=result.refused,
        confidence=result.confidence,
        recall=recall,
        grounded=grounded,
        valid_pairs=valid,
        total_pairs=total,
    )


def evaluate() -> EvalReport:
    """在暫存資料庫上執行評估集與困難題。

    LLM 開啟時拋出 LLMEnabledError。
    """
    if llm.is_enabled():
        raise LLMEnabledError(
            "已開啟 LLM（LLM_BASE_URL、LLM_MODEL），請清除後再執行評估。"
        )
    dataset_bytes = (EVAL_DIR / "dataset.json").read_bytes()
    fingerprints = input_fingerprints()
    del fingerprints["dataset.json"]  # 以實際評估的內容另外計算
    calibrated_min, calibrated_high = suggest_thresholds()
    with _seeded_database() as conn:
        retriever = RerankingRetriever.from_connection(conn)
        outcomes = tuple(
            _outcome(
                conn,
                item,
                retriever.search(item["query"], top_k=RECALL_TOP_K),
                ask(conn, item["query"], retriever=retriever),
            )
            for item in json.loads(dataset_bytes)
        )
        hard = tuple(
            _outcome(
                conn,
                item,
                retriever.search(item["query"], top_k=RECALL_TOP_K),
                build_answer(conn, item["query"], retriever=retriever),
            )
            for item in _load("hard.json")
        )
    return EvalReport(
        min_score=config.RETRIEVAL_MIN_SCORE,
        high_score=config.RETRIEVAL_HIGH_SCORE,
        calibrated_min=calibrated_min,
        calibrated_high=calibrated_high,
        dataset_sha256=_sha256(dataset_bytes),
        outcomes=outcomes,
        hard=hard,
        input_sha256=tuple(fingerprints.items()),
    )


def suggest_thresholds() -> tuple[float, float]:
    """只依校準集以固定公式建議（MIN, HIGH），以拒答優先。

    結果不滿足 u < MIN < HIGH < 1（u 為不可答題最高分）時拋出 ValueError。
    """
    with _seeded_database() as conn:
        retriever = RerankingRetriever.from_connection(conn)
        scores: dict[bool, list[float]] = {True: [], False: []}
        for item in _load("calibration.json"):
            hits = retriever.search(item["query"], top_k=1)
            scores[item["answerable"]].append(hits[0].score if hits else 0.0)

    highest = max(scores[False])
    top = min(max(highest, SCORE_EPSILON), 1 - SCORE_EPSILON)
    logit = math.log(top / (1 - top)) + config.RERANK_LOGIT_MARGIN
    minimum = round(1 / (1 + math.exp(-logit)), 3)
    high = max(statistics.median(scores[True]), minimum + 0.001)
    high = round(high, 3)
    if not highest < minimum < high < 1:
        raise ValueError(
            f"校準結果不滿足 u < MIN < HIGH < 1：u={highest}、MIN={minimum}、HIGH={high}"
        )
    return minimum, high


def _percent(value: float | None) -> str:
    """表格用的比例；不適用時顯示破折號。"""
    return "—" if value is None else f"{value:.0%}"


def render_report(report: EvalReport) -> str:
    """將評估結果轉為 Markdown。"""
    hard = report.hard_metrics
    former_status = (
        "本版達到該值。"
        if report.metrics.answer_rate >= FORMER_MIN_ANSWER_RATE
        else "本版仍低於該值。"
    )
    lines = [
        "# 檢索與引文評估報告",
        "",
        "本檔由 `run_eval.py` 產生，請勿手動修改。",
        "",
        "## 重現方式",
        "",
        "```bash",
        "python backend/eval/run_eval.py",
        "```",
        "",
        f"重排序模型 `{config.RERANK_MODEL}` 首次執行時會下載到模型快取目錄"
        "（可用 `FIELD_COPILOT_MODEL_DIR` 指定）。",
        "",
        "## 執行環境",
        "",
        f"- 模型：`{config.RERANK_MODEL}`",
        f"- 模型 revision：`{config.RERANK_REVISION or '未固定'}`",
        f"- fastembed：{version('fastembed')}",
        f"- onnxruntime：{version('onnxruntime')}",
        "",
        "## 門檻值與校準方式",
        "",
        f"- `RETRIEVAL_MIN_SCORE`：{report.min_score}",
        f"- `RETRIEVAL_HIGH_SCORE`：{report.high_score}",
        f"- {report.calibration_text}",
        "",
        "兩個門檻只由校準集 `calibration.json` 以固定公式決定（`run_eval.py --calibrate`），"
        "以拒答優先：MIN 取不可答題最高 Top-1 分數，在 logit 上加 "
        f"{config.RERANK_LOGIT_MARGIN} 後轉回分數；"
        "HIGH 取可答題 Top-1 中位數與 MIN + 0.001 的較大者。",
        "",
        "## 其他設定",
        "",
        *(f"- `{name}`：{getattr(config, name)}" for name in REPORTED_SETTINGS),
        "",
        "## 輸入指紋",
        "",
        f"- `dataset.json` SHA-256：`{report.dataset_sha256}`",
        *(f"- `{name}` SHA-256：`{digest}`" for name, digest in report.input_sha256),
        "",
        "## 指標",
        "",
        "| 指標 | 實測 | 門檻 | 結果 |",
        "| :-- | :-- | :-- | :-- |",
    ]
    lines += [
        f"| {g.name} | {g.value} | {g.threshold} | {'達標' if g.passed else '未達標'} |"
        for g in report.gates
    ]
    lines += [
        f"| 可答題作答率 | {report.answer_rate_text} | 只報告 | — |",
        f"| 答案含依據率 | {report.grounded_rate:.3f} | 只報告 | — |",
        "",
        "「可答題作答率」與「答案含依據率」只呈現結果，不設門檻。",
        "",
        "## 逐題結果",
        "",
        "| 題號 | 題型 | 問題 | Top-1 | 回應 | 檢索相關度 | Recall@3 | 含依據 | 有效引文 |",
        "| :-- | :-- | :-- | --: | :-- | :-- | --: | --: | --: |",
    ]
    lines += [
        f"| {o.id} | {'可答' if o.answerable else '不可答'} | {o.query} "
        f"| {o.top_score:.3f} | {'拒答' if o.refused else '作答'} | {o.confidence} "
        f"| {_percent(o.recall)} | {_percent(o.grounded)} "
        f"| {o.valid_pairs}/{o.total_pairs} |"
        for o in report.outcomes
    ]
    lines += [
        "",
        "## 困難題（不設門檻）",
        "",
        "`hard.json` 是口語化的原始題目，只用來呈現檢索的限制，"
        "不影響驗收結果，也不用於決定門檻；其中原校準題的分數曾促成加入單字評分，"
        "因此這裡的 Recall@3 不是獨立量測。",
        "",
        "| 指標 | 實測 |",
        "| :-- | :-- |",
        f"| Recall@3 | {hard.recall:.3f} |",
        f"| 可答題作答率 | {hard.answer_rate:.3f}（{hard.answered}/{hard.answerable}） |",
        f"| 不可答題拒答率 | "
        f"{hard.refused / hard.unanswerable if hard.unanswerable else 0.0:.3f}"
        f"（{hard.refused}/{hard.unanswerable}） |",
        "",
        "## 限制",
        "",
        "- 門檻依校準集（含先前各版驗收題）以固定公式決定。",
        "- 第一版題目在字面檢索下表現不佳；看過分數後改用較貼近文件用詞的問法重出題，"
        "原題保留為困難題，並加入單字評分。其後拒答門檻公式改版，"
        "第一版驗收題併入校準集並另出第二版驗收題，可答題作答率改為只報告。"
        "之後因字面檢索未通過，改用本機重排序模型，第二版驗收題也併入校準集。"
        "第三版驗收未通過：檢索召回與不可答題拒答都未達門檻，"
        "其中只重排少量候選段落會漏掉正解，因此改為重排序所有字面分數大於 0 的段落；"
        "拒答未達標的部分沒有另作針對性修改。第三版驗收題併入校準集。",
        "- 本版為第四次驗收嘗試，通過與否的參考價值低於一次通過。",
        f"- 可答題作答率原設內部門檻 {FORMER_MIN_ANSWER_RATE}，"
        "因當時的字面檢索無法在拒答全對的前提下達到而取消，改為只報告；"
        f"{former_status}",
        "- 本版驗收題在檢索權重與門檻公式定案後，由看不到檢索器與分數的作者另出。",
        "- 作答率偏低代表本系統寧可拒答，部分文件有依據的問題也會被拒答。",
        "- 題數少，單一題目就會明顯影響比例。",
        "- 文件與題目皆為合成，不代表實際校園的提問分布。",
        f"- 使用本機重排序模型 `{config.RERANK_MODEL}`："
        "所有字面分數大於 0 的段落都由模型重排序，再依分數拒答。",
        "- 候選仍來自字面檢索，字面分數為 0 的段落無法靠重排序找回。",
        "- 主題相近但文件未載明細節的問題，可能未被拒答。",
        "- 引文有效只代表引文出自原文，不代表該句回答了問題。",
        "- 引文是從分塊逐字抽取，引文有效率主要用於防程式錯誤，不代表回答品質。",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """執行評估或校準；全部達標回傳 0，未達標 1，LLM 開啟而拒絕執行 2。"""
    parser = argparse.ArgumentParser(description="檢索與引文評估")
    parser.add_argument("--output", type=Path, default=EVAL_DIR / "results.md")
    parser.add_argument("--calibrate", action="store_true", help="只印出建議門檻")
    args = parser.parse_args(argv)

    if args.calibrate:
        minimum, high = suggest_thresholds()
        print(f"RETRIEVAL_MIN_SCORE={minimum}")
        print(f"RETRIEVAL_HIGH_SCORE={high}")
        return 0

    try:
        report = evaluate()
    except LLMEnabledError as error:
        print(error, file=sys.stderr)
        return 2
    args.output.write_text(render_report(report), encoding="utf-8")
    for gate in report.gates:
        status = "達標" if gate.passed else "未達標"
        print(f"{gate.name}：{gate.value}（門檻 {gate.threshold}）{status}")
    print(f"可答題作答率：{report.answer_rate_text}（只報告）")
    print(report.calibration_text)
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
