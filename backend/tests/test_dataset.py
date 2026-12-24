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
ALL_ITEMS = DATASET + CALIBRATION


def _common_length(left: str, right: str) -> int:
    """最長共同子字串長度。"""
    matcher = SequenceMatcher(None, left, right, autojunk=False)
    return matcher.find_longest_match().size


@pytest.mark.parametrize(
    ("items", "prefix", "total", "answerable"),
    [(DATASET, "q", 15, 12), (CALIBRATION, "c", 12, 8)],
)
def test_structure(
    items: list[dict], prefix: str, total: int, answerable: int
) -> None:
    """欄位、編號、題數與題型正確。"""
    assert [q["id"] for q in items] == [f"{prefix}{i:02d}" for i in range(1, total + 1)]
    assert sum(q["answerable"] for q in items) == answerable
    for q in items:
        assert set(q) == {"id", "query", "answerable", "style", "evidence", "note"}
        assert q["answerable"] == (q["style"] != "unanswerable")
        assert q["style"] in ("direct", "paraphrase", "unanswerable")
        assert q["note"]
        assert len(q["evidence"]) in ((1, 2) if q["answerable"] else (0,))


def test_coverage_and_separation() -> None:
    """文件涵蓋、改寫題數量，以及兩檔不重複。"""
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


def test_paraphrase_shares_at_most_three_chars() -> None:
    """改寫題與 evidence 的最長共同子字串不超過 3 字。"""
    for q in ALL_ITEMS:
        if q["style"] == "paraphrase":
            assert all(
                _common_length(q["query"], e["quote"]) <= 3 for e in q["evidence"]
            )
