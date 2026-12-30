"""集中設定。

職責：統一管理檢索與引文門檻、timeout、環境變數與常數。
規格章節：第 5 節
實作里程碑：M1

所有常數於 import 時讀取同名環境變數（資料庫路徑為 FIELD_COPILOT_DB_PATH，
模型快取目錄為 FIELD_COPILOT_MODEL_DIR）。
使用端一律寫 `config.X`，測試才能以 monkeypatch 覆寫。
"""

import os
from pathlib import Path


def _env_int(name: str, default: int) -> int:
    """讀取整數環境變數，未設定時回傳預設值。"""
    return int(os.environ.get(name) or default)


def _env_float(name: str, default: float) -> float:
    """讀取浮點數環境變數，未設定時回傳預設值。"""
    return float(os.environ.get(name) or default)


# 資料庫路徑
DB_PATH: Path = Path(
    os.environ.get("FIELD_COPILOT_DB_PATH")
    or Path(__file__).resolve().parents[1] / "data" / "field_copilot.db"
)

# 檢索門檻（由 `python backend/eval/run_eval.py --calibrate` 依校準集決定）
RETRIEVAL_MIN_SCORE: float = _env_float("RETRIEVAL_MIN_SCORE", 0.724)
RETRIEVAL_HIGH_SCORE: float = _env_float("RETRIEVAL_HIGH_SCORE", 0.885)
RETRIEVAL_TOP_K: int = _env_int("RETRIEVAL_TOP_K", 3)

# 重排序（本機 cross-encoder）
DEFAULT_RERANK_MODEL = "BAAI/bge-reranker-base"
# 預設模型的 Hugging Face commit；更換時須重跑評估。
DEFAULT_RERANK_REVISION = "2cfc18c9415c912f9d8155881c133215df768a70"
RERANK_MODEL: str = os.environ.get("RERANK_MODEL") or DEFAULT_RERANK_MODEL
# 空字串代表不固定版本：改用其他模型又未指定 revision 時，沿用 fastembed 的下載行為。
RERANK_REVISION: str = os.environ.get("RERANK_REVISION") or (
    DEFAULT_RERANK_REVISION
    if RERANK_MODEL.lower() == DEFAULT_RERANK_MODEL.lower()
    else ""
)
# 語料小，所有字面分數大於 0 的段落都重排序（預設值須不小於分塊總數）。
RERANK_CANDIDATES: int = _env_int("RERANK_CANDIDATES", 1000)
RERANK_LOGIT_MARGIN: float = _env_float("RERANK_LOGIT_MARGIN", 0.5)
MODEL_CACHE_DIR: Path = Path(
    os.environ.get("FIELD_COPILOT_MODEL_DIR")
    or Path(__file__).resolve().parents[1] / "data" / "models"
)

# 模型下載累計超過此秒數後，不再開始下一次重試（進行中的嘗試不中斷）。
MODEL_DOWNLOAD_RETRY_BUDGET_SECONDS: float = _env_float(
    "MODEL_DOWNLOAD_RETRY_BUDGET_SECONDS", 120
)

# 抽取式回答
ANSWER_MAX_SENTENCES: int = _env_int("ANSWER_MAX_SENTENCES", 3)

# 選配 LLM（OpenAI-compatible）；網址與模型都有值才開啟，本機服務可省略金鑰。
LLM_BASE_URL: str = os.environ.get("LLM_BASE_URL") or ""
LLM_MODEL: str = os.environ.get("LLM_MODEL") or ""
LLM_API_KEY: str = os.environ.get("LLM_API_KEY") or ""
LLM_TIMEOUT_SECONDS: float = _env_float("LLM_TIMEOUT_SECONDS", 15)
# 同時進行的呼叫上限；逾時後仍在執行的背景執行緒也佔名額。
LLM_MAX_CONCURRENT_CALLS: int = _env_int("LLM_MAX_CONCURRENT_CALLS", 8)
# 草稿潤飾回覆的字數上限，超過時沿用範本骨架。
DRAFT_POLISH_MAX_CHARS: int = _env_int("DRAFT_POLISH_MAX_CHARS", 15_000)

# 文件分塊
CHUNK_MAX_CHARS: int = _env_int("CHUNK_MAX_CHARS", 450)
CHUNK_OVERLAP_CHARS: int = _env_int("CHUNK_OVERLAP_CHARS", 60)

# 引文校驗
CITATION_MIN_QUOTE_CHARS: int = _env_int("CITATION_MIN_QUOTE_CHARS", 6)
CITATION_NGRAM_MIN_COVERAGE: float = _env_float("CITATION_NGRAM_MIN_COVERAGE", 0.25)

# 待更新文件判定
DOCUMENT_STALE_DAYS: int = _env_int("DOCUMENT_STALE_DAYS", 180)

# 單一文件分塊上限
MAX_CHUNKS_PER_DOCUMENT: int = _env_int("MAX_CHUNKS_PER_DOCUMENT", 200)
# 同時進行重排序的上限
RERANK_MAX_CONCURRENCY: int = _env_int("RERANK_MAX_CONCURRENCY", 2)
# 同時進行問答、建立草稿等模型工作的請求上限（至少 1），超過時立即回模型不可用。
# 不可接近同步路由的執行緒池大小（約 40），否則其他端點會一起停住。
# 知識庫愈大，每個請求佔用名額愈久，503 會增加。
RERANK_MAX_PENDING: int = _env_int("RERANK_MAX_PENDING", 8)
# 等待模型載入鎖、等待推論名額的期限（秒）；兩段各自計算。
RERANK_WAIT_SECONDS: float = _env_float("RERANK_WAIT_SECONDS", 30)

# API 輸入上限
UPLOAD_MAX_BYTES: int = _env_int("UPLOAD_MAX_BYTES", 1_048_576)
QUERY_MAX_CHARS: int = _env_int("QUERY_MAX_CHARS", 500)

# 自評省時預設值（分鐘）
FEEDBACK_DEFAULT_SAVED_MINUTES: int = _env_int("FEEDBACK_DEFAULT_SAVED_MINUTES", 5)
EXPORT_DEFAULT_SAVED_MINUTES: int = _env_int("EXPORT_DEFAULT_SAVED_MINUTES", 15)
