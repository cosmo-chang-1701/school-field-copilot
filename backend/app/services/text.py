"""共用文字工具。

職責：文字正規化、去標點與字元 n-gram，供檢索與引文校驗共用。
規格章節：第 5.2、5.3 節
"""

import unicodedata


def normalize_text(text: str) -> str:
    """NFKC 正規化，連續空白壓成單一空格並去頭尾空白；不改大小寫。"""
    return " ".join(unicodedata.normalize("NFKC", text).split())


def strip_punctuation(text: str) -> str:
    """NFKC 正規化並轉小寫後，只保留文字與數字。"""
    normalized = unicodedata.normalize("NFKC", text).lower()
    return "".join(char for char in normalized if char.isalnum())


def char_ngrams(text: str, n: int) -> list[str]:
    """直接在輸入字串上滑動取 n-gram；長度不足回傳空清單。"""
    if n < 1:
        raise ValueError("n 必須大於或等於 1")
    return [text[start : start + n] for start in range(len(text) - n + 1)]
