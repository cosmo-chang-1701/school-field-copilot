"""評估集與校準集的結構與誠信規則測試。"""

import json
from difflib import SequenceMatcher
from pathlib import Path

import pytest

from app.seed_data import DOCUMENTS
from app.services.kb import chunk_document

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"
CONTENTS = {doc["title"]: doc["content"] for doc in DOCUMENTS}


def _load(name: str) -> list[dict]:
    """讀取評估檔。"""
    return json.loads((EVAL_DIR / name).read_text(encoding="utf-8"))


DATASET = _load("dataset.json")
CALIBRATION = _load("calibration.json")
HARD = _load("hard.json")
NEW_ITEMS = DATASET + CALIBRATION
ALL_ITEMS = NEW_ITEMS + HARD


def _common_length(left: str, right: str) -> int:
    """最長共同子字串長度。"""
    matcher = SequenceMatcher(None, left, right, autojunk=False)
    return matcher.find_longest_match().size


def _assert_item_shape(q: dict) -> None:
    """單題欄位與題型一致。"""
    assert set(q) == {"id", "query", "answerable", "style", "evidence", "note"}
    assert q["answerable"] == (q["style"] != "unanswerable")
    assert q["style"] in ("direct", "paraphrase", "unanswerable")
    assert q["note"]
    assert len(q["evidence"]) in ((1, 2) if q["answerable"] else (0,))


@pytest.mark.parametrize(
    ("items", "prefix", "total", "answerable"),
    [(DATASET, "q", 15, 12), (CALIBRATION, "c", 27, 20)],
)
def test_structure(
    items: list[dict], prefix: str, total: int, answerable: int
) -> None:
    """欄位、編號、題數與題型正確。"""
    assert [q["id"] for q in items] == [f"{prefix}{i:02d}" for i in range(1, total + 1)]
    assert sum(q["answerable"] for q in items) == answerable
    for q in items:
        _assert_item_shape(q)


def test_hard_structure() -> None:
    """困難題為原評估集接原校準集，欄位與編號不變。"""
    expected = [f"q{i:02d}" for i in range(1, 16)] + [f"c{i:02d}" for i in range(1, 13)]
    assert [q["id"] for q in HARD] == expected
    assert sum(q["answerable"] for q in HARD) == 20
    for q in HARD:
        _assert_item_shape(q)


def test_coverage_and_separation() -> None:
    """文件涵蓋、改寫題數量，以及各檔題目不重複。"""
    for title in CONTENTS:
        hits = [any(e["document_title"] == title for e in q["evidence"]) for q in DATASET]
        assert sum(hits) >= 2
        assert any(
            e["document_title"] == title for q in CALIBRATION for e in q["evidence"]
        )
    assert sum(q["style"] == "paraphrase" for q in DATASET) >= 3
    assert sum(q["style"] == "paraphrase" for q in CALIBRATION) >= 2
    assert len({q["query"] for q in ALL_ITEMS}) == len(ALL_ITEMS)
    assert not {e["quote"] for q in DATASET for e in q["evidence"]} & {
        e["quote"] for q in CALIBRATION for e in q["evidence"]
    }


def test_evidence_fits_in_one_chunk() -> None:
    """evidence 為單行原文、在文件中恰出現一次，且完整落在某個分塊內。"""
    for q in ALL_ITEMS:
        for e in q["evidence"]:
            content = CONTENTS[e["document_title"]]
            quote = e["quote"]
            assert 6 <= len(quote) <= 60 and "\n" not in quote
            assert content.count(quote) == 1
            assert any(
                quote in chunk.content
                for chunk in chunk_document(e["document_title"], content)
            )


def test_queries_do_not_copy_documents() -> None:
    """可答題不含任一文件連續 8 字以上的原文。"""
    for q in ALL_ITEMS:
        if q["answerable"]:
            assert all(_common_length(q["query"], c) < 8 for c in CONTENTS.values())


def test_dataset_quotes_are_fresh() -> None:
    """驗收題的 evidence 不得與校準集、困難題的引文相同或互相包含。"""
    used = [e["quote"] for q in CALIBRATION + HARD for e in q["evidence"]]
    reused = [
        q["id"]
        for q in DATASET
        if any(
            e["quote"] in old or old in e["quote"] for e in q["evidence"] for old in used
        )
    ]
    assert not reused
