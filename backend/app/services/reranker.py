"""重排序服務。

職責：以字面檢索取候選分塊，再用本機 cross-encoder 重新評分排序。
規格章節：第 5.2 節
實作里程碑：M1
"""

import contextlib
import json
import logging
import math
import re
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from functools import lru_cache
from pathlib import Path

from app import config
from app.services.errors import UnavailableError
from app.services.retriever import NgramBM25Retriever, Retriever, SearchHit

# 輸入查詢與候選文字，回傳同順序的 logit。
Scorer = Callable[[str, Sequence[str]], Sequence[float]]


MODEL_UNAVAILABLE_MESSAGE = "重排序模型暫時無法使用，請稍後再試。"
MODEL_BUSY_MESSAGE = "系統忙碌或模型準備中，請稍後再試。"

logger = logging.getLogger(__name__)

# lru_cache 本身不防並發首次呼叫，需另以鎖保護載入。
_load_lock = threading.Lock()
# 限制同時推論的數量；至少為 1，避免設定錯誤造成永久等待。
_inference_slots = threading.BoundedSemaphore(max(1, config.RERANK_MAX_CONCURRENCY))
# 目前佔用名額的請求數；_local 記錄本執行緒是否已佔用，避免重複計數。
_pending_lock = threading.Lock()
_pending = 0
_local = threading.local()


def _busy() -> UnavailableError:
    """超過上限或等待逾時的錯誤。"""
    return UnavailableError("MODEL_UNAVAILABLE", MODEL_BUSY_MESSAGE)


@contextmanager
def admitted() -> Iterator[None]:
    """為目前的請求佔用一個名額；額滿時立即拒絕，離開時一定歸還。

    同一執行緒內再次進入不重複計數。須在建立索引等耗時工作之前進入。
    """
    global _pending
    if getattr(_local, "held", False):
        yield
        return
    with _pending_lock:
        if _pending >= max(1, config.RERANK_MAX_PENDING):
            raise _busy()
        _pending += 1
    _local.held = True
    try:
        yield
    finally:
        _local.held = False
        with _pending_lock:
            _pending -= 1


def request_slot(retriever: object | None) -> AbstractContextManager[None]:
    """使用預設檢索器（retriever 為 None）時佔用名額；呼叫端自備時不佔用。"""
    return admitted() if retriever is None else nullcontext()


@contextmanager
def _acquired(
    lock: "threading.Lock | threading.Semaphore", timeout: float | None
) -> Iterator[None]:
    """在期限內取得鎖或名額，逾時拋出 UnavailableError；timeout 為 None 時一直等。"""
    if timeout is not None:
        timeout = min(max(0.0, timeout), threading.TIMEOUT_MAX)
    # Lock 不接受 None；不限期時不帶參數。
    if not (lock.acquire() if timeout is None else lock.acquire(timeout=timeout)):
        raise _busy()
    try:
        yield
    finally:
        lock.release()


@lru_cache(maxsize=None)
def _create_model(name: str, cache_dir: Path):
    """建立模型（快取中沒有時會下載）；失敗不會被快取。"""
    # 延遲匯入：匯入本模組時不載入推論套件與模型。
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    options = {}
    if config.RERANK_REVISION:
        options["specific_model_path"] = str(
            _pinned_snapshot(
                TextCrossEncoder.list_supported_models(),
                name,
                cache_dir,
                config.RERANK_REVISION,
            )
        )
    return TextCrossEncoder(model_name=name, cache_dir=str(cache_dir), **options)


# 下載指定版本時一併取得、但缺少時不影響載入判定的檔案（repo 中不一定存在）。
_OPTIONAL_FILES = (
    "config.json",
    "special_tokens_map.json",
    "preprocessor_config.json",
)
# 下載最多嘗試次數；兩次嘗試之間等待 3、9 秒。
_DOWNLOAD_ATTEMPTS = 3
# 伺服器暫時性錯誤的 HTTP 狀態碼。
_TRANSIENT_STATUS = (408, 429, 500, 502, 503, 504)
# revision 為完整 commit SHA（SHA-1 或 SHA-256）。
_COMMIT_SHA_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


class _CommitMismatchError(ValueError):
    """伺服器回傳的 commit 與固定的 revision 不同。"""


def _find_model(supported: list[dict], name: str) -> dict | None:
    """fastembed 支援清單中的模型描述；不支援時回傳 None。"""
    return next((m for m in supported if m["model"].lower() == name.lower()), None)


def _required_files(model: dict) -> list[str]:
    """載入模型不可缺少的檔案。"""
    return [
        model["model_file"],
        *model.get("additional_files", []),
        "tokenizer.json",
        "tokenizer_config.json",
    ]


def _repo_dir(model: dict, cache_dir: Path) -> Path:
    """此模型在快取中的 repo 目錄。"""
    from huggingface_hub.file_download import repo_folder_name

    repo_id = model["sources"]["hf"]
    return cache_dir / repo_folder_name(repo_id=repo_id, repo_type="model")


def _commit(repo_dir: Path, revision: str) -> str:
    """revision 為分支或標籤時，以快取的 refs 換成 commit。"""
    if _COMMIT_SHA_RE.fullmatch(revision):
        return revision
    try:
        return (repo_dir / "refs" / revision).read_text(encoding="utf-8").strip()
    except OSError:
        return revision


def _sizes_file(repo_dir: Path, commit: str) -> Path:
    """本程式下載後記錄檔案大小的位置。"""
    return repo_dir / "field_copilot_sizes" / f"{commit}.json"


def _read_json(path: Path) -> dict | None:
    """讀取快取中的中繼資料；不存在時為空白，無法讀取或格式不符時回傳 None。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _valid_sizes(entries: object) -> tuple[dict[str, int], bool]:
    """挑出大小為非負整數的項目；第二個值表示是否有格式不符的內容。"""
    if not isinstance(entries, dict):
        return {}, True
    sizes = {
        name: size
        for name, size in entries.items()
        if type(size) is int and size >= 0
    }
    return sizes, len(sizes) != len(entries)


def _field_of(meta: object, *keys: str) -> object:
    """依序取出第一個有值的欄位；meta 不是物件時回傳 None。"""
    if not isinstance(meta, dict):
        return None
    return next((meta[key] for key in keys if meta.get(key) is not None), None)


def _recorded_sizes(repo_dir: Path, commit: str) -> tuple[dict[str, int], bool]:
    """快取中記錄的檔案大小，後面的來源優先；第二個值表示是否有異常的紀錄。

    依序為 fastembed 的 files_metadata.json、huggingface_hub 的檔案清單、本程式的紀錄。
    格式不符的內容略過不用。
    """
    metadata = _read_json(repo_dir / "files_metadata.json")
    tree = _read_json(repo_dir / "trees" / f"{commit}.json")
    own = _read_json(_sizes_file(repo_dir, commit))
    damaged = metadata is None or tree is None or own is None

    prefix = f"snapshots/{commit}/"
    sources = [
        {
            name.removeprefix(prefix): _field_of(meta, "size")
            for name, meta in (metadata or {}).items()
            if name.startswith(prefix)
        }
    ]
    files = tree.get("files") if tree else {}
    if isinstance(files, dict):
        files = {
            name: _field_of(meta, "lfs_size", "size") for name, meta in files.items()
        }
    sources += [files, own or {}]

    sizes: dict[str, int] = {}
    for source in sources:
        valid, invalid = _valid_sizes(source)
        sizes.update(valid)
        damaged = damaged or invalid
    return sizes, damaged


def _is_complete(
    model: dict, cache_dir: Path, revision: str, *, strict: bool = False
) -> bool:
    """指定版本的快取是否完整：必要檔案都在，且大小與紀錄相符（不連網）。

    strict 時，有異常的紀錄且本程式沒有涵蓋全部必要檔案的紀錄，也視為不完整。
    """
    repo_dir = _repo_dir(model, cache_dir)
    commit = _commit(repo_dir, revision)
    sizes, damaged = _recorded_sizes(repo_dir, commit)
    required = _required_files(model)
    if strict and damaged:
        own, _ = _valid_sizes(_read_json(_sizes_file(repo_dir, commit)))
        if not set(required) <= own.keys():
            return False
    for name in (*required, *_OPTIONAL_FILES):
        path = repo_dir / "snapshots" / commit / name
        if not path.is_file():
            if name in required or name in sizes:
                return False
        elif name in sizes and path.stat().st_size != sizes[name]:
            return False
    return True


def _fetch_files(model: dict, cache_dir: Path, revision: str) -> None:
    """逐檔下載；大小不符的既有檔案強制重新下載。

    不用 snapshot_download：它列出檔案清單的請求沒有逾時。每個檔案下載前先以
    有逾時的請求取得大小，連線被接受卻不回應時會失敗而不是一直等。
    """
    from huggingface_hub import (
        constants,
        get_hf_file_metadata,
        hf_hub_download,
        hf_hub_url,
    )
    from huggingface_hub.errors import RemoteEntryNotFoundError

    # Xet 傳輸在儲存端不回應時不會逾時，改用有讀取逾時的一般 HTTP 下載。
    constants.HF_HUB_DISABLE_XET = True
    repo_id = model["sources"]["hf"]
    required = _required_files(model)
    sizes: dict[str, int] = {}
    commit = revision
    # 權重最後下載：中途中斷時必要檔案一定不齊，下次會繼續下載。
    for name in (*_OPTIONAL_FILES, *reversed(required)):
        try:
            meta = get_hf_file_metadata(
                hf_hub_url(repo_id, name, revision=revision),
                timeout=constants.HF_HUB_ETAG_TIMEOUT,
            )
        except RemoteEntryNotFoundError:
            if name in required:
                raise
            continue
        if _COMMIT_SHA_RE.fullmatch(revision) and meta.commit_hash != revision:
            # 缺少 X-Repo-Commit 多半是代理或網路問題：不下載，但可沿用既有檔案。
            if not meta.commit_hash:
                raise ConnectionError("伺服器未回傳 commit，無法核對版本")
            raise _CommitMismatchError(
                f"伺服器回傳的 commit 與固定的 revision {revision} 不一致"
            )
        commit = meta.commit_hash or commit
        for force in (False, True):
            path = Path(
                hf_hub_download(
                    repo_id,
                    name,
                    revision=revision,
                    cache_dir=str(cache_dir),
                    force_download=force,
                )
            )
            if meta.size is None or path.stat().st_size == meta.size:
                break
        else:
            raise ValueError(f"下載的 {name} 大小不符")
        if meta.size is not None:
            sizes[name] = meta.size

    target = _sizes_file(_repo_dir(model, cache_dir), commit)
    # 唯讀快取寫不進紀錄時，只是少了下次的大小比對。
    with contextlib.suppress(OSError):
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(sizes), encoding="utf-8")
        temporary.replace(target)


def _is_permanent(exc: Exception) -> bool:
    """重試也不會成功的錯誤。

    hf_hub_download 連不到伺服器時拋出 LocalEntryNotFoundError，須看原始錯誤。
    """
    import httpx2
    from huggingface_hub.errors import (
        EntryNotFoundError,
        HfHubHTTPError,
        LocalEntryNotFoundError,
        RepositoryNotFoundError,
        RevisionNotFoundError,
    )

    if isinstance(exc, LocalEntryNotFoundError):
        cause = exc.__cause__
        if isinstance(cause, HfHubHTTPError):
            return cause.response.status_code not in _TRANSIENT_STATUS
        return not isinstance(cause, httpx2.TransportError)
    if isinstance(
        exc,
        (
            _CommitMismatchError,
            EntryNotFoundError,
            RepositoryNotFoundError,
            RevisionNotFoundError,
        ),
    ):
        return True
    if isinstance(exc, HfHubHTTPError):
        return exc.response.status_code not in _TRANSIENT_STATUS
    return False


def _download(
    model: dict, cache_dir: Path, revision: str, attempts: int = _DOWNLOAD_ATTEMPTS
) -> None:
    """下載指定版本，暫時性錯誤重試；離線或遠端沒有該版本時立即失敗。

    huggingface_hub 內部另有重試，因此累計時間超過
    MODEL_DOWNLOAD_RETRY_BUDGET_SECONDS 後不再開始下一次。
    """
    from huggingface_hub import constants

    deadline = time.monotonic() + config.MODEL_DOWNLOAD_RETRY_BUDGET_SECONDS
    for attempt in range(1, attempts + 1):
        try:
            _fetch_files(model, cache_dir, revision)
            return
        except Exception as exc:
            if (
                attempt == attempts
                or time.monotonic() + 3**attempt >= deadline
                or constants.is_offline_mode()
                or _is_permanent(exc)
            ):
                raise
            logger.warning(
                "模型下載失敗（第 %d 次），稍後重試：%s", attempt, type(exc).__name__
            )
            time.sleep(3**attempt)


def _pinned_snapshot(
    supported: list[dict], name: str, cache_dir: Path, revision: str
) -> Path:
    """回傳指定 revision 的模型目錄；快取完整時不連網，否則下載或修復。

    fastembed 不接受 revision，因此自行取得檔案，再以 specific_model_path 交給它。
    """
    from fastembed.common.onnx_external_data import link_external_data

    model = _find_model(supported, name)
    if model is None:
        raise ValueError(f"fastembed 不支援重排序模型 {name}")
    if not _is_complete(model, cache_dir, revision, strict=True):
        # 只有紀錄異常（檔案本身通過比對）時只嘗試一次，連不上就沿用。
        usable = _is_complete(model, cache_dir, revision)
        try:
            _download(model, cache_dir, revision, 1 if usable else _DOWNLOAD_ATTEMPTS)
        except _CommitMismatchError:
            raise
        except Exception as exc:
            # 只有紀錄異常、檔案本身通過比對時，離線仍可使用。
            if not _is_complete(model, cache_dir, revision):
                raise
            logger.warning(
                "快取紀錄異常且無法重新下載，沿用現有檔案：%s", type(exc).__name__
            )
        if not _is_complete(model, cache_dir, revision):
            raise ValueError(f"重排序模型檔案不完整（revision {revision}）")
    repo_dir = _repo_dir(model, cache_dir)
    path = repo_dir / "snapshots" / _commit(repo_dir, revision)
    # 有外部權重檔的模型需要這一步；唯讀快取失敗時留給載入階段回報。
    with contextlib.suppress(OSError):
        link_external_data(path, model["model_file"], model.get("additional_files", []))
    return path


def is_cached() -> bool:
    """模型快取中是否已有目前設定版本的完整檔案（不連網、不載入）。"""
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    model = _find_model(TextCrossEncoder.list_supported_models(), config.RERANK_MODEL)
    if model is None:
        return False
    if config.RERANK_REVISION:
        return _is_complete(model, config.MODEL_CACHE_DIR, config.RERANK_REVISION)
    snapshots = _repo_dir(model, config.MODEL_CACHE_DIR) / "snapshots"
    return any(snapshots.glob("*/**/*.onnx"))


def _load_model(name: str, cache_dir: Path, *, timeout: float | None = None):
    """取得模型，同一行程只載入一次；載入失敗時拋出 UnavailableError。

    timeout 只限制等待其他執行緒載入的時間，自己執行的下載與載入不受限。
    """
    with _acquired(_load_lock, timeout):
        try:
            return _create_model(name, cache_dir)
        except Exception as exc:
            logger.exception("重排序模型載入失敗")
            raise UnavailableError(
                "MODEL_UNAVAILABLE", MODEL_UNAVAILABLE_MESSAGE
            ) from exc


def preload() -> None:
    """預先下載並載入重排序模型；失敗時拋出 UnavailableError。"""
    _load_model(config.RERANK_MODEL, config.MODEL_CACHE_DIR)


def _model_scorer(query: str, documents: Sequence[str]) -> list[float]:
    """預設評分器：本機重排序模型。

    忙碌（超過 RERANK_MAX_PENDING 或等待超過 RERANK_WAIT_SECONDS）時
    拋出 UnavailableError。
    """
    with admitted():
        model = _load_model(
            config.RERANK_MODEL,
            config.MODEL_CACHE_DIR,
            timeout=config.RERANK_WAIT_SECONDS,
        )
        with _acquired(_inference_slots, config.RERANK_WAIT_SECONDS):
            return list(model.rerank(query, documents))


def _sigmoid(logit: float) -> float:
    """將 logit 轉為 0 到 1 的分數，避免指數溢位。"""
    if logit >= 0:
        return 1 / (1 + math.exp(-logit))
    odds = math.exp(logit)
    return odds / (1 + odds)


class RerankingRetriever:
    """在基礎檢索器之上做重排序。"""

    def __init__(
        self,
        base: Retriever,
        *,
        scorer: Scorer | None = None,
        candidates: int | None = None,
    ) -> None:
        """scorer 與 candidates 未指定時用本機模型與設定值。"""
        self._base = base
        self._scorer = scorer or _model_scorer
        self._candidates = (
            config.RERANK_CANDIDATES if candidates is None else candidates
        )

    @classmethod
    def from_connection(cls, conn: sqlite3.Connection) -> "RerankingRetriever":
        """以字面檢索器為基礎建立。"""
        return cls(NgramBM25Retriever.from_connection(conn))

    def search(self, query: str, top_k: int = 3) -> list[SearchHit]:
        """重排候選後回傳前 top_k 筆，依分數遞減、chunk_id 遞增。"""
        if top_k < 1:
            raise ValueError("top_k 必須大於或等於 1")
        candidates = self._base.search(query, self._candidates)
        if not candidates:
            return []
        logits = self._scorer(
            query,
            [f"{hit.chunk.section_path}\n{hit.chunk.content}" for hit in candidates],
        )
        hits = [
            SearchHit(candidate.chunk, _sigmoid(float(logit)))
            for candidate, logit in zip(candidates, logits, strict=True)
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.chunk.chunk_id))
        return hits[:top_k]
