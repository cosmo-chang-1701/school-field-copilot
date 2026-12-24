"""共用文字工具測試。"""

import pytest

from app.services.text import char_ngrams, normalize_text, strip_punctuation


def test_normalize_text_applies_nfkc_and_collapses_whitespace() -> None:
    """全形轉半形、空白壓縮，且保留大小寫。"""
    assert normalize_text(" ２１　 天\n\t前 ") == "21 天 前"
    assert normalize_text("Ａbc") == "Abc"
    assert normalize_text("  \n ") == ""


def test_strip_punctuation_keeps_letters_and_digits() -> None:
    """只保留文字與數字並轉小寫。"""
    assert strip_punctuation("Ａ甲，乙 ２。") == "a甲乙2"
    assert strip_punctuation("，。！ ") == ""


def test_char_ngrams_slides_over_input() -> None:
    """直接滑動取 n-gram，不做正規化。"""
    assert char_ngrams("甲乙丙", 2) == ["甲乙", "乙丙"]
    assert char_ngrams("甲 乙", 2) == ["甲 ", " 乙"]
    assert char_ngrams("甲", 2) == []
    assert char_ngrams("", 1) == []


@pytest.mark.parametrize("n", [0, -1])
def test_char_ngrams_rejects_non_positive_n(n: int) -> None:
    """n 小於 1 時拋出 ValueError。"""
    with pytest.raises(ValueError):
        char_ngrams("甲乙", n)
