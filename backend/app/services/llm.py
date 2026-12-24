"""選配的 LLM adapter。

職責：呼叫 OpenAI-compatible 的 chat completions，所有失敗一律轉為 LLMError。
規格章節：第 5.3、5.4 節
實作里程碑：M2

log 只記用途與例外類別名稱，不得記錄金鑰、提問、文件內容或模型輸出。
"""

import json
import logging
import re
import threading
import time

import httpx2

from app import config

MAX_RESPONSE_BYTES = 1_048_576

_FENCE_RE = re.compile(r"\A```[^\n`]*\n(.*?)\n?```\Z", re.DOTALL)
_logger = logging.getLogger(__name__)
_slots = threading.BoundedSemaphore(config.LLM_MAX_CONCURRENT_CALLS)


class LLMError(Exception):
    """LLM 呼叫失敗。"""


class LLMOutputError(LLMError):
    """LLM 回覆的內容不符要求。"""


def is_enabled() -> bool:
    """服務網址與模型名稱都有設定時才算開啟。"""
    return bool(config.LLM_BASE_URL and config.LLM_MODEL)


def strip_code_fence(text: str) -> str:
    """去掉包住整段回覆的 Markdown 程式碼圍欄。"""
    stripped = text.strip()
    match = _FENCE_RE.match(stripped)
    return match[1].strip() if match else stripped


def warn_fallback(purpose: str, error: Exception) -> None:
    """記錄一次退回；只含用途與例外類別名稱。"""
    cause = error.__cause__ or error
    _logger.warning("LLM %s失敗，改用無 LLM 路徑（%s）", purpose, type(cause).__name__)


def _request(messages: list[dict[str, str]], deadline: float) -> str:
    """送出請求並取出回覆文字；讀取回應時逐塊檢查期限與大小。"""
    # 要求不壓縮並讀原始位元組，大小上限才不會被解壓縮放大。
    headers = {"Accept-Encoding": "identity"}
    if config.LLM_API_KEY:
        headers["Authorization"] = f"Bearer {config.LLM_API_KEY}"
    body = bytearray()
    with httpx2.Client(
        follow_redirects=False, timeout=config.LLM_TIMEOUT_SECONDS
    ) as client:
        with client.stream(
            "POST",
            f"{config.LLM_BASE_URL.rstrip('/')}/chat/completions",
            headers=headers,
            json={"model": config.LLM_MODEL, "messages": messages, "stream": False},
        ) as response:
            if not response.is_success:
                raise LLMError(f"LLM 服務回應 HTTP {response.status_code}。")
            for block in response.iter_raw():
                body += block
                if len(body) > MAX_RESPONSE_BYTES:
                    raise LLMError("LLM 回應超過大小上限。")
                if time.monotonic() > deadline:
                    raise LLMError("LLM 回應逾時。")
    content = json.loads(bytes(body))["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise LLMOutputError("LLM 回覆內容為空。")
    try:
        content.encode("utf-8")
    except UnicodeEncodeError as error:
        raise LLMOutputError("LLM 回覆含無法編碼的字元。") from error
    return content


def chat(messages: list[dict[str, str]]) -> str:
    """呼叫 LLM 並回傳回覆文字；超過整體期限或任何失敗都拋出 LLMError。"""
    timeout = config.LLM_TIMEOUT_SECONDS
    deadline = time.monotonic() + timeout
    outcome: list[str | Exception] = []
    slots = _slots
    if not slots.acquire(blocking=False):
        raise LLMError("LLM 同時呼叫數已達上限。")

    def run() -> None:
        """在背景執行緒送出請求，留下回覆或例外。"""
        try:
            outcome.append(_request(messages, deadline))
        except Exception as error:
            outcome.append(error)
        finally:
            slots.release()

    # 連線與回應標頭階段無法逐塊檢查期限，改由呼叫端限時等待。
    worker = threading.Thread(target=run, daemon=True)
    try:
        worker.start()
    except Exception as error:
        slots.release()
        raise LLMError("LLM 呼叫失敗。") from error
    try:
        worker.join(timeout)
    except Exception as error:
        # 期限設定值無法使用（無限大、非數字或過大）。
        raise LLMError("LLM 呼叫失敗。") from error
    if not outcome:
        raise LLMError("LLM 回應逾時。")
    result = outcome[0]
    if isinstance(result, LLMError):
        raise result
    if isinstance(result, Exception):
        raise LLMError("LLM 呼叫失敗。") from result
    return result
