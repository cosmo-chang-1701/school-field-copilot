"""資料結構定義。

職責：定義 API 與服務層使用的 Pydantic schemas。
規格章節：第 3、5 節
實作里程碑：M1（問答結果：引文、答案句、回答）、M2（API 請求與回應、草稿、回饋等其餘結構）
"""

from typing import Literal

from pydantic import BaseModel


class Citation(BaseModel):
    """一則引文：quote 為指定分塊的逐字片段。"""

    id: str
    chunk_id: int
    document_id: int
    document_title: str
    section_path: str
    quote: str


class AnswerSentence(BaseModel):
    """一句答案與其引用的引文 id。"""

    text: str
    citation_ids: list[str]


class AnswerResult(BaseModel):
    """一次提問的回答或拒答結果。"""

    question_id: int | None
    query: str
    refused: bool
    confidence: Literal["high", "medium", "low"]
    message: str
    sentences: list[AnswerSentence]
    citations: list[Citation]
    top_score: float
