"""版本固定的測試：模型 revision、鎖定檔、基底映像與 CI；不連網、不載入模型。"""

import importlib
import json
import re
import tomllib
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import httpx2
import huggingface_hub
import pytest
from fastembed.rerank import cross_encoder
from huggingface_hub.errors import (
    HfHubHTTPError,
    LocalEntryNotFoundError,
    RemoteEntryNotFoundError,
)

from app import config
from app.services import reranker

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
MODEL = {
    "model": "org/model",
    "sources": {"hf": "org/model-onnx"},
    "model_file": "onnx/model.onnx",
    "additional_files": [],
}
FILES = ("onnx/model.onnx", "tokenizer.json", "tokenizer_config.json")


@pytest.fixture
def reload_config(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """讓測試以不同環境變數重新讀取設定，結束後還原。"""
    monkeypatch.delenv("RERANK_MODEL", raising=False)
    monkeypatch.delenv("RERANK_REVISION", raising=False)
    yield
    monkeypatch.undo()
    importlib.reload(config)


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({}, "default"),
        ({"RERANK_MODEL": "baai/BGE-reranker-base"}, "default"),
        ({"RERANK_MODEL": "org/model"}, ""),
        ({"RERANK_MODEL": "org/model", "RERANK_REVISION": "abc"}, "abc"),
        ({"RERANK_REVISION": "abc"}, "abc"),
    ],
)
def test_revision_follows_model(
    monkeypatch: pytest.MonkeyPatch,
    reload_config: None,
    env: dict[str, str],
    expected: str,
) -> None:
    """只有預設模型套用內建 revision，環境變數優先。"""
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    importlib.reload(config)

    if expected == "default":
        expected = config.DEFAULT_RERANK_REVISION
    assert config.RERANK_REVISION == expected


def _snapshot(cache: Path, revision: str = "abc") -> Path:
    return cache / "models--org--model-onnx" / "snapshots" / revision


class FakeHub:
    """假的 Hub：每個必要檔案 4 bytes，可指定前幾次請求失敗。"""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, cache: Path, failures: int = 0
    ) -> None:
        self.cache = cache
        self.failures = failures
        self.requests: list[tuple[str, float]] = []
        self.downloads: list[tuple[str, bool]] = []
        monkeypatch.setattr(huggingface_hub, "get_hf_file_metadata", self.metadata)
        monkeypatch.setattr(huggingface_hub, "hf_hub_download", self.download)
        monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_OFFLINE", False)
        monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_DISABLE_XET", False)
        monkeypatch.setattr(reranker.time, "sleep", lambda seconds: None)

    def metadata(self, url: str, *, timeout: float) -> SimpleNamespace:
        name = url.split("/resolve/abc/")[1]
        self.requests.append((name, timeout))
        if self.failures:
            self.failures -= 1
            raise TimeoutError("不回應")
        if name not in FILES:
            raise RemoteEntryNotFoundError("沒有這個檔案", response=_not_found(url))
        return SimpleNamespace(size=4, commit_hash="abc")

    def download(self, repo_id: str, name: str, **options: object) -> str:
        assert (repo_id, options["revision"]) == ("org/model-onnx", "abc")
        path = _snapshot(self.cache) / name
        force = bool(options["force_download"])
        self.downloads.append((name, force))
        if force or not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"good")
        return str(path)


def _not_found(url: str) -> httpx2.Response:
    return httpx2.Response(404, request=httpx2.Request("HEAD", url))


def _pin(cache: Path) -> Path:
    return reranker._pinned_snapshot([MODEL], "ORG/Model", cache, "abc")


def test_pinned_snapshot_downloads_then_reuses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """缺檔時下載指定 revision，每個請求都有逾時；之後不再連網。"""
    hub = FakeHub(monkeypatch, tmp_path)

    assert _pin(tmp_path) == _snapshot(tmp_path)
    assert hub.downloads[-1] == ("onnx/model.onnx", False)
    assert all(timeout > 0 for _, timeout in hub.requests)
    assert huggingface_hub.constants.HF_HUB_DISABLE_XET

    hub.requests.clear()
    _pin(tmp_path)
    assert hub.requests == []


def test_truncated_file_is_downloaded_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """大小與紀錄不符的檔案強制重新下載，其他檔案沿用。"""
    hub = FakeHub(monkeypatch, tmp_path)
    weights = _pin(tmp_path) / "onnx/model.onnx"
    weights.write_bytes(b"g")
    hub.downloads.clear()

    _pin(tmp_path)

    assert weights.read_bytes() == b"good"
    assert [name for name, force in hub.downloads if force] == ["onnx/model.onnx"]


@pytest.mark.parametrize("source", ["trees", "files_metadata"])
def test_existing_cache_sizes_are_checked(tmp_path: Path, source: str) -> None:
    """沿用 huggingface_hub 或 fastembed 留下的大小紀錄，不需連網即可判斷。"""
    for name in FILES:
        path = _snapshot(tmp_path) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"good")
    repo = tmp_path / "models--org--model-onnx"

    def record(size: int) -> None:
        if source == "trees":
            (repo / "trees").mkdir(exist_ok=True)
            data = {"files": {"onnx/model.onnx": {"size": 1, "lfs_size": size}}}
            (repo / "trees/abc.json").write_text(json.dumps(data))
        else:
            data = {"snapshots/abc/onnx/model.onnx": {"size": size}}
            (repo / "files_metadata.json").write_text(json.dumps(data))

    record(4)
    assert reranker._is_complete(MODEL, tmp_path, "abc")
    record(5)
    assert not reranker._is_complete(MODEL, tmp_path, "abc")


@pytest.mark.parametrize(("failures", "succeeds"), [(2, True), (99, False)])
def test_download_retries_transient_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failures: int, succeeds: bool
) -> None:
    """暫時性錯誤最多嘗試三次。"""
    hub = FakeHub(monkeypatch, tmp_path, failures)

    if succeeds:
        _pin(tmp_path)
    else:
        with pytest.raises(TimeoutError):
            _pin(tmp_path)
        assert len(hub.requests) == 3


def test_offline_download_is_not_retried(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """離線模式缺檔時立即失敗。"""
    hub = FakeHub(monkeypatch, tmp_path, 99)
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_OFFLINE", True)

    with pytest.raises(TimeoutError):
        _pin(tmp_path)

    assert len(hub.requests) == 1


def test_pinned_snapshot_rejects_unknown_model(tmp_path: Path) -> None:
    """fastembed 不支援的模型名稱直接失敗。"""
    with pytest.raises(ValueError, match="不支援"):
        reranker._pinned_snapshot([MODEL], "org/other", tmp_path, "abc")


def test_create_model_passes_pinned_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """固定版本時以 specific_model_path 交給 fastembed。"""
    built: list[dict] = []

    class Model:
        @staticmethod
        def list_supported_models() -> list[dict]:
            return [MODEL]

        def __init__(self, **options: object) -> None:
            built.append(options)

    FakeHub(monkeypatch, tmp_path)
    monkeypatch.setattr(cross_encoder, "TextCrossEncoder", Model)
    monkeypatch.setattr(config, "RERANK_REVISION", "abc")

    reranker._create_model.cache_clear()
    try:
        reranker._create_model("org/model", tmp_path)
    finally:
        reranker._create_model.cache_clear()

    assert built[0]["specific_model_path"] == str(_snapshot(tmp_path))


def test_is_cached_requires_pinned_revision(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """只有指定 revision 的檔案齊全才算已快取，repo 名稱取自模型來源。"""
    monkeypatch.setattr(config, "MODEL_CACHE_DIR", tmp_path)
    monkeypatch.setattr(config, "RERANK_MODEL", "org/model")
    monkeypatch.setattr(
        cross_encoder.TextCrossEncoder, "list_supported_models", lambda: [MODEL]
    )
    for name in FILES:
        path = _snapshot(tmp_path, "old") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"good")

    monkeypatch.setattr(config, "RERANK_REVISION", "new")
    assert not reranker.is_cached()
    monkeypatch.setattr(config, "RERANK_REVISION", "old")
    assert reranker.is_cached()
    (_snapshot(tmp_path, "old") / "tokenizer.json").unlink()
    assert not reranker.is_cached()


def _locked(name: str) -> dict[str, str]:
    """鎖定檔中的套件版本；每個套件都必須固定版本並附雜湊。"""
    text = (BACKEND / name).read_text(encoding="utf-8")
    joined = text.replace("\\\n", " ")
    versions = {}
    for line in joined.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(r"([a-z0-9._-]+)==(\S+)", line)
        assert match and "--hash=sha256:" in line, line[:80]
        versions[match[1]] = match[2]
    return versions


def test_lockfiles_cover_declared_dependencies() -> None:
    """宣告的依賴都在鎖定檔內，且執行期版本與開發版一致。"""
    project = tomllib.loads((BACKEND / "pyproject.toml").read_text("utf-8"))["project"]
    runtime = _locked("requirements.lock")
    dev = _locked("requirements-dev.lock")

    names = [re.match(r"[A-Za-z0-9._-]+", d)[0] for d in project["dependencies"]]
    assert set(names) <= runtime.keys()
    assert "pytest" in dev
    assert runtime.items() <= dev.items()


def test_images_and_actions_are_pinned() -> None:
    """基底映像固定到 digest，GitHub Actions 固定到 commit SHA。"""
    for path in ("backend/Dockerfile", "frontend/Dockerfile"):
        lines = (ROOT / path).read_text("utf-8").splitlines()
        images = [line.split()[1] for line in lines if line.startswith("FROM ")]
        assert images
        for image in images:
            assert re.search(r":[\w.-]+@sha256:[0-9a-f]{64}$", image), image

    workflow = (ROOT / ".github/workflows/ci.yml").read_text("utf-8")
    uses = re.findall(r"uses:\s*(.+)", workflow)
    assert uses
    for item in uses:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+", item), item
    assert workflow.count("persist-credentials: false") == workflow.count(
        "uses: actions/checkout@"
    )


def _unreachable(cause: Exception) -> Exception:
    """仿 hf_hub_download：連不到伺服器時以 LocalEntryNotFoundError 包住原因。"""
    error = LocalEntryNotFoundError("快取中沒有檔案")
    error.__cause__ = cause
    return error


def _status_error(status: int) -> HfHubHTTPError:
    request = httpx2.Request("HEAD", "https://hub.invalid/x")
    response = httpx2.Response(status, request=request)
    return HfHubHTTPError("錯誤", response=response)


@pytest.mark.parametrize(
    ("cause", "attempts"),
    [
        (httpx2.ConnectError("斷線"), 3),
        (httpx2.ReadTimeout("逾時"), 3),
        (_status_error(503), 3),
        (_status_error(403), 1),
        (OSError("設定問題"), 1),
    ],
)
def test_local_entry_error_retries_by_cause(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cause: Exception, attempts: int
) -> None:
    """下載時斷線造成的 LocalEntryNotFoundError 會重試。"""
    FakeHub(monkeypatch, tmp_path)
    calls: list[str] = []

    def download(repo_id: str, name: str, **options: object) -> str:
        calls.append(name)
        raise _unreachable(cause)

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", download)

    with pytest.raises(LocalEntryNotFoundError):
        _pin(tmp_path)

    assert len(calls) == attempts


_RECORDS = (
    "files_metadata.json",
    "trees/abc.json",
    "field_copilot_sizes/abc.json",
)
_DAMAGED = (
    "{",
    "[]",
    '{"files": []}',
    '{"files": {"onnx/model.onnx": 5}}',
    '{"snapshots/abc/onnx/model.onnx": {}}',
    '{"onnx/model.onnx": "4"}',
    "[" * 100_000,
)


def _damage(cache: Path, record: str, text: str) -> None:
    path = cache / "models--org--model-onnx" / record
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.mark.parametrize("record", _RECORDS)
@pytest.mark.parametrize("text", _DAMAGED)
def test_damaged_record_never_fails_permanently(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, record: str, text: str
) -> None:
    """任一紀錄格式異常都能完成下載與載入，損壞的檔案也會重抓。"""
    hub = FakeHub(monkeypatch, tmp_path)
    weights = _pin(tmp_path) / "onnx/model.onnx"
    _damage(tmp_path, record, text)
    if record == _RECORDS[2]:
        weights.write_bytes(b"g")

    assert _pin(tmp_path) == _snapshot(tmp_path)
    assert weights.read_bytes() == b"good"
    hub.requests.clear()
    _pin(tmp_path)
    assert hub.requests == []


def test_damaged_record_triggers_refetch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """本程式的紀錄異常時重新向伺服器比對大小，截斷的檔案重抓。"""
    hub = FakeHub(monkeypatch, tmp_path)
    weights = _pin(tmp_path) / "onnx/model.onnx"
    _damage(tmp_path, _RECORDS[2], "{")
    weights.write_bytes(b"g")
    hub.requests.clear()

    _pin(tmp_path)

    assert hub.requests
    assert weights.read_bytes() == b"good"


def test_damaged_record_offline_uses_existing_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """只有紀錄異常時，離線仍使用齊全的檔案；缺檔時照常失敗。"""
    hub = FakeHub(monkeypatch, tmp_path)
    path = _pin(tmp_path)
    (tmp_path / "models--org--model-onnx/field_copilot_sizes/abc.json").unlink()
    _damage(tmp_path, _RECORDS[0], "{")
    hub.failures = 99
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_OFFLINE", True)

    assert _pin(tmp_path) == path
    (path / "tokenizer.json").unlink()
    with pytest.raises(TimeoutError):
        _pin(tmp_path)


def test_commit_must_match_pinned_revision(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """伺服器回傳的 commit 與固定的 SHA 不同時，不下載也不重試。"""
    hub = FakeHub(monkeypatch, tmp_path)
    requests: list[str] = []

    def metadata(url: str, *, timeout: float) -> SimpleNamespace:
        requests.append(url)
        return SimpleNamespace(size=4, commit_hash="b" * 40)

    monkeypatch.setattr(huggingface_hub, "get_hf_file_metadata", metadata)

    with pytest.raises(ValueError, match="不一致"):
        reranker._pinned_snapshot([MODEL], "org/model", tmp_path, "a" * 40)

    assert len(requests) == 1
    assert hub.downloads == []


def test_missing_commit_header_downloads_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """沒有本機檔案時，缺少 commit 標頭視為連線問題：重試後失敗、不下載。"""
    hub = FakeHub(monkeypatch, tmp_path)
    requests: list[str] = []

    def metadata(url: str, *, timeout: float) -> SimpleNamespace:
        requests.append(url)
        return SimpleNamespace(size=4, commit_hash=None)

    monkeypatch.setattr(huggingface_hub, "get_hf_file_metadata", metadata)

    with pytest.raises(ConnectionError):
        reranker._pinned_snapshot([MODEL], "org/model", tmp_path, "a" * 40)

    assert len(requests) == 3
    assert hub.downloads == []


@pytest.mark.parametrize("offline_cause", ["missing_header", "disconnected"])
def test_damaged_record_tries_once_then_uses_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, offline_cause: str
) -> None:
    """只有紀錄損壞且連不上（或缺標頭）時，嘗試一次即沿用現有檔案。"""
    revision = "a" * 40
    for name in FILES:
        path = _snapshot(tmp_path, revision) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"good")
    _damage(tmp_path, _RECORDS[0], "{")
    FakeHub(monkeypatch, tmp_path)
    requests: list[str] = []

    def metadata(url: str, *, timeout: float) -> SimpleNamespace:
        requests.append(url)
        if offline_cause == "disconnected":
            raise httpx2.ConnectError("斷線")
        return SimpleNamespace(size=4, commit_hash=None)

    monkeypatch.setattr(huggingface_hub, "get_hf_file_metadata", metadata)

    path = reranker._pinned_snapshot([MODEL], "org/model", tmp_path, revision)

    assert path == _snapshot(tmp_path, revision)
    assert len(requests) == 1


@pytest.mark.parametrize(("status", "attempts"), [(403, 1), (503, 3)])
def test_head_http_error_retries_by_status(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: int, attempts: int
) -> None:
    """本程式的 HEAD 請求與函式庫路徑一樣依狀態碼決定是否重試。"""
    FakeHub(monkeypatch, tmp_path)
    requests: list[str] = []

    def metadata(url: str, *, timeout: float) -> SimpleNamespace:
        requests.append(url)
        raise _status_error(status)

    monkeypatch.setattr(huggingface_hub, "get_hf_file_metadata", metadata)

    with pytest.raises(HfHubHTTPError):
        _pin(tmp_path)

    assert len(requests) == attempts


@pytest.mark.parametrize(
    ("seconds", "attempts"), [(1, 3), (50, 3), (60, 2), (397, 1)]
)
def test_download_retry_budget(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, seconds: int, attempts: int
) -> None:
    """累計時間（虛擬時鐘）超過時限後不再開始下一次嘗試。"""
    FakeHub(monkeypatch, tmp_path)
    now = 0.0
    calls: list[str] = []

    def sleep(duration: float) -> None:
        nonlocal now
        now += duration

    def metadata(url: str, *, timeout: float) -> SimpleNamespace:
        calls.append(url)
        sleep(seconds)
        raise TimeoutError("不回應")

    monkeypatch.setattr(
        reranker, "time", SimpleNamespace(monotonic=lambda: now, sleep=sleep)
    )
    monkeypatch.setattr(config, "MODEL_DOWNLOAD_RETRY_BUDGET_SECONDS", 120.0)
    monkeypatch.setattr(huggingface_hub, "get_hf_file_metadata", metadata)

    with pytest.raises(TimeoutError):
        _pin(tmp_path)

    assert len(calls) == attempts
