"""已提交的評估報告是否過期；不需模型，CI 一定執行。

只比對輸入與設定：程式邏輯改動不會被偵測，仍須在本機重跑 run_eval.py。
"""

import json
import os
import re
import runpy
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
EVAL_DIR = BACKEND / "eval"
sys.path.insert(0, str(EVAL_DIR))

import run_eval  # noqa: E402

from app import config  # noqa: E402

REPORT = (EVAL_DIR / "results.md").read_text(encoding="utf-8")
# 在此明列，run_eval.REPORTED_SETTINGS 縮短時測試才會失敗。
SETTINGS = (
    "RETRIEVAL_TOP_K",
    "RERANK_CANDIDATES",
    "RERANK_LOGIT_MARGIN",
    "ANSWER_MAX_SENTENCES",
    "CHUNK_MAX_CHARS",
    "CHUNK_OVERLAP_CHARS",
    "CITATION_MIN_QUOTE_CHARS",
    "CITATION_NGRAM_MIN_COVERAGE",
)
STALE = "評估報告已過期，請在本機執行 python backend/eval/run_eval.py 並提交 results.md"


@pytest.fixture(scope="module")
def defaults() -> dict:
    """不受執行者環境變數影響的 config 預設值。"""
    with pytest.MonkeyPatch.context() as patch:
        # 另外執行一份 config.py，不動到已匯入的模組。
        patch.setattr(os, "environ", {})
        return runpy.run_path(config.__file__)


def _field(pattern: str) -> str | tuple[str, ...]:
    """取出報告中唯一符合的欄位；多個擷取群組時回傳 tuple。"""
    found = re.findall(pattern, REPORT, re.MULTILINE)
    assert len(found) == 1, f"報告缺少欄位或重複（{pattern}）。{STALE}"
    return found[0]


def _setting(name: str) -> str:
    """報告中某項設定的值。"""
    return _field(rf"^- `{re.escape(name)}`：(.+)$")


def _metric(name: str) -> str:
    """指標表中某項的實測值；該項須只有一列且結果為達標。"""
    value, status = _field(
        rf"^\| {re.escape(name)} \| ([^|]+?) \| [^|]+ \| ([^|]+?) \|$"
    )
    assert status == "達標", f"{name} 在報告中{status}"
    return value


@pytest.mark.parametrize(
    "name",
    ["dataset.json", "calibration.json", "hard.json", "seed_data.DOCUMENTS"],
)
def test_inputs_unchanged(name: str) -> None:
    """題庫與種子文件和產生報告時相同。"""
    recorded = _field(rf"^- `{re.escape(name)}` SHA-256：(.*)$")

    assert re.fullmatch(r"`[0-9a-f]{64}`", recorded), f"{name} 雜湊格式錯誤。{STALE}"
    assert recorded.strip("`") == run_eval.input_fingerprints()[name], f"{name} 已變更。{STALE}"


@pytest.mark.parametrize(
    "name",
    ["RETRIEVAL_MIN_SCORE", "RETRIEVAL_HIGH_SCORE", *SETTINGS],
)
def test_settings_match_defaults(defaults: dict, name: str) -> None:
    """報告使用的門檻與設定等於 config 預設值。"""
    assert _setting(name) == str(defaults[name]), f"{name} 已變更。{STALE}"


def test_reported_settings_complete() -> None:
    """受檢清單、run_eval 的清單與報告「其他設定」三者一致。"""
    section = _field(r"^## 其他設定\n\n((?:- .+\n)+)")

    assert re.findall(r"^- `(\w+)`：", section, re.MULTILINE) == list(SETTINGS)
    assert run_eval.REPORTED_SETTINGS == SETTINGS


def test_eval_refuses_llm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """LLM 開啟時評估直接結束、不寫報告。"""
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://llm.invalid/v1")
    monkeypatch.setattr(config, "LLM_MODEL", "test-model")

    def reached_model() -> None:
        raise AssertionError("LLM 守門失效，評估走到了需要模型的步驟")

    # 守門失效時直接失敗，不讓 CI 下載模型。
    monkeypatch.setattr(run_eval, "suggest_thresholds", reached_model)
    output = tmp_path / "results.md"

    assert run_eval.main(["--output", str(output)]) == 2
    assert not output.exists()


def test_fingerprints_ignore_crlf(monkeypatch: pytest.MonkeyPatch) -> None:
    """CRLF 與 LF 的輸入得到相同指紋。"""
    expected = run_eval.input_fingerprints()
    read_bytes = Path.read_bytes
    # 先正規化再轉換，CRLF 簽出時才不會變成 \r\r\n。
    monkeypatch.setattr(
        Path,
        "read_bytes",
        lambda path: read_bytes(path)
        .replace(b"\r\n", b"\n")
        .replace(b"\n", b"\r\n"),
    )
    monkeypatch.setattr(
        run_eval,
        "DOCUMENTS",
        [
            doc
            | {"content": doc["content"].replace("\r\n", "\n").replace("\n", "\r\n")}
            for doc in run_eval.DOCUMENTS
        ],
    )

    assert run_eval.input_fingerprints() == expected


def test_thresholds_match_calibration_record(defaults: dict) -> None:
    """報告記錄的校準建議值等於預設門檻且註明一致；校準集本身由雜湊把關。"""
    minimum, high, status = _field(
        r"^- 校準建議值 MIN=([\d.]+)、HIGH=([\d.]+)；(.+)$"
    )

    assert status == "目前門檻與校準結果一致", f"{status}。{STALE}"
    assert (float(minimum), float(high)) == (
        defaults["RETRIEVAL_MIN_SCORE"],
        defaults["RETRIEVAL_HIGH_SCORE"],
    ), f"門檻與校準建議值不符。{STALE}"


def test_model_matches_defaults(defaults: dict) -> None:
    """模型名稱與 revision 等於 config 預設值。"""
    assert _field(r"^- 模型：`(.+)`$") == defaults["RERANK_MODEL"], STALE
    revision = defaults["RERANK_REVISION"] or "未固定"
    assert _field(r"^- 模型 revision：`(.+)`$") == revision, STALE


@pytest.mark.parametrize("package", ["fastembed", "onnxruntime"])
def test_packages_match_lock(package: str) -> None:
    """推論套件版本等於鎖定檔。"""
    lock = (BACKEND / "requirements.lock").read_text(encoding="utf-8")
    locked = re.findall(rf"^{package}==([^\s;\\]+)", lock, re.MULTILINE)

    assert [_field(rf"^- {package}：(\S+)$")] == locked, f"{package} 版本不符。{STALE}"


def test_every_question_has_a_result_row() -> None:
    """逐題結果的列數與題號和驗收題庫一致。"""
    dataset = json.loads((EVAL_DIR / "dataset.json").read_text(encoding="utf-8"))
    section = _field(r"^## 逐題結果\n\n((?:\|.*\n)+)")
    rows = section.splitlines()[2:]  # 略過表頭與分隔列

    assert [row.split("|")[1].strip() for row in rows] == [
        item["id"] for item in dataset
    ], STALE


def test_acceptance_metrics() -> None:
    """驗收指標由數值判定，不只看報告的「達標」字樣。"""
    dataset = json.loads((EVAL_DIR / "dataset.json").read_text(encoding="utf-8"))
    unanswerable = sum(not item["answerable"] for item in dataset)

    assert float(_metric("Recall@3")) >= 0.85
    validity = re.fullmatch(r"100\.0%（(\d+)/(\d+)）", _metric("引文有效率"))
    assert validity and int(validity[1]) == int(validity[2]) > 0
    assert unanswerable == 3
    assert _metric("拒答正確率") == "3/3"
