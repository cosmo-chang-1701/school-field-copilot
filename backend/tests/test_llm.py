"""LLM adapter 測試：只連本機迴路的假服務。"""

import json
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import config
from app.services import llm

KEY = "test-key"
PROMPT = "測試用的提問內容"
MESSAGES = [{"role": "user", "content": PROMPT}]


def _body(content: object) -> bytes:
    """chat completions 的回應內容。"""
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode()


@dataclass
class FakeService:
    """假服務的回應設定與收到的請求。"""

    status: int = 200
    body: bytes = _body("好")
    headers: dict[str, str] = field(default_factory=dict)
    delay: float = 0.0
    drip: float = 0.0
    drip_headers: bool = False
    requests: list[tuple[str, str | None, dict]] = field(default_factory=list)


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeService]:
    """在本機啟動假服務，並讓 config 指向它。"""
    fake = FakeService()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            payload = json.loads(self.rfile.read(length))
            fake.requests.append(
                (self.path, self.headers["Authorization"], payload)
            )
            time.sleep(fake.delay)
            try:
                self._respond()
            except OSError:
                pass  # 用戶端已放棄連線。

        def _respond(self) -> None:
            if fake.drip_headers:
                self.wfile.write(b"HTTP/1.0 200 OK\r\n")
                for _ in range(20):
                    self.wfile.write(b"X-Drip: 1\r\n")
                    time.sleep(0.05)
                return
            self.send_response(fake.status)
            for name, value in fake.headers.items():
                self.send_header(name, value)
            self.end_headers()
            if not fake.drip:
                self.wfile.write(fake.body)
                return
            for byte in fake.body:
                self.wfile.write(bytes([byte]))
                time.sleep(fake.drip)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    url = f"http://127.0.0.1:{server.server_port}/v1/"
    monkeypatch.setattr(config, "LLM_BASE_URL", url)
    monkeypatch.setattr(config, "LLM_MODEL", "m")
    monkeypatch.setattr(config, "LLM_API_KEY", KEY)
    yield fake
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize(
    ("url", "model", "enabled"),
    [("", "", False), ("u", "", False), ("", "m", False), ("u", "m", True)],
)
def test_is_enabled(
    monkeypatch: pytest.MonkeyPatch, url: str, model: str, enabled: bool
) -> None:
    """網址與模型都有值才開啟。"""
    monkeypatch.setattr(config, "LLM_BASE_URL", url)
    monkeypatch.setattr(config, "LLM_MODEL", model)
    assert llm.is_enabled() is enabled


def test_chat_success(service: FakeService) -> None:
    """請求帶模型、訊息與金鑰，回傳回覆文字。"""
    assert llm.chat(MESSAGES) == "好"
    path, authorization, payload = service.requests[0]
    assert path == "/v1/chat/completions"
    assert authorization == f"Bearer {KEY}"
    assert payload == {"model": "m", "messages": MESSAGES, "stream": False}


def test_chat_without_key(
    service: FakeService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """沒有金鑰時不送 Authorization。"""
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    llm.chat(MESSAGES)
    assert service.requests[0][1] is None


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (401, _body("好")),
        (500, _body("好")),
        (200, b"not json"),
        (200, b"{}"),
        (200, b'{"choices": []}'),
        (200, _body(None)),
        (200, _body("  ")),
        (200, _body("好\ud800")),
        (200, _body("x" * llm.MAX_RESPONSE_BYTES)),
    ],
)
def test_chat_bad_response(service: FakeService, status: int, body: bytes) -> None:
    """非 2xx、格式錯誤、空內容與過大回應都轉為 LLMError。"""
    service.status, service.body = status, body
    with pytest.raises(llm.LLMError):
        llm.chat(MESSAGES)


def test_chat_does_not_follow_redirect(service: FakeService) -> None:
    """轉址視為失敗，轉址目標收不到請求。"""
    service.status, service.headers = 307, {"Location": "/elsewhere"}
    with pytest.raises(llm.LLMError):
        llm.chat(MESSAGES)
    assert [request[0] for request in service.requests] == ["/v1/chat/completions"]


@pytest.mark.parametrize(
    "slow", [{"delay": 1.0}, {"drip": 0.05}, {"drip_headers": True}]
)
def test_chat_deadline(
    service: FakeService, monkeypatch: pytest.MonkeyPatch, slow: dict
) -> None:
    """不回應、內文滴流或標頭滴流都受整體期限限制。"""
    monkeypatch.setattr(config, "LLM_TIMEOUT_SECONDS", 0.3)
    for name, value in slow.items():
        setattr(service, name, value)
    started = time.monotonic()
    with pytest.raises(llm.LLMError):
        llm.chat(MESSAGES)
    assert time.monotonic() - started < 0.8


@pytest.mark.parametrize("url", ["http://127.0.0.1:9/v1", "不是網址"])
def test_chat_unreachable(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    """連不上或網址錯誤轉為 LLMError。"""
    monkeypatch.setattr(config, "LLM_BASE_URL", url)
    monkeypatch.setattr(config, "LLM_MODEL", "m")
    with pytest.raises(llm.LLMError):
        llm.chat(MESSAGES)


def test_log_has_no_key_or_prompt(
    service: FakeService, caplog: pytest.LogCaptureFixture
) -> None:
    """失敗與退回的 log 只有用途與例外類別。"""
    caplog.set_level("DEBUG")
    service.body = b"not json"
    with pytest.raises(llm.LLMError) as caught:
        llm.chat(MESSAGES)
    llm.warn_fallback("問答組句", caught.value)
    assert "JSONDecodeError" in caplog.text
    assert KEY not in caplog.text and PROMPT not in caplog.text


def test_chat_concurrency_limit(
    service: FakeService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """名額用完即失敗且不送出請求；呼叫結束後釋放名額。"""
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(llm, "_slots", slots)
    with slots:
        with pytest.raises(llm.LLMError):
            llm.chat(MESSAGES)
    assert not service.requests
    service.status = 500
    with pytest.raises(llm.LLMError):
        llm.chat(MESSAGES)
    service.status = 200
    assert llm.chat(MESSAGES) == "好"


@pytest.mark.parametrize("timeout", [float("inf"), float("nan"), 1e20])
def test_chat_unusable_timeout(
    service: FakeService, monkeypatch: pytest.MonkeyPatch, timeout: float
) -> None:
    """無法使用的期限設定轉為 LLMError。"""
    monkeypatch.setattr(config, "LLM_TIMEOUT_SECONDS", timeout)
    with pytest.raises(llm.LLMError):
        llm.chat(MESSAGES)


def test_chat_thread_start_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """執行緒無法啟動時轉為 LLMError 並釋放名額。"""
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(llm, "_slots", slots)

    def fail(self: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(threading.Thread, "start", fail)
    with pytest.raises(llm.LLMError):
        llm.chat(MESSAGES)
    assert slots.acquire(blocking=False)


def test_chat_releases_slot_after_drip_timeout(
    service: FakeService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """內文滴流逾時後，名額在期限後不久即可再取得。"""
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(llm, "_slots", slots)
    monkeypatch.setattr(config, "LLM_TIMEOUT_SECONDS", 0.3)
    service.drip = 0.05
    with pytest.raises(llm.LLMError):
        llm.chat(MESSAGES)
    assert slots.acquire(timeout=0.5)
