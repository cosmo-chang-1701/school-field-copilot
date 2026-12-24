"""錯誤回應格式。

職責：將各類例外統一轉為 {"error_code": str, "message": str}。
實作里程碑：M2
"""

import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException

from app.models import ErrorResponse
from app.services.errors import (
    ConflictError,
    InvalidInputError,
    NotFoundError,
    ServiceError,
    TooLargeError,
    UnavailableError,
)

logger = logging.getLogger(__name__)

INTERNAL_ERROR_MESSAGE = "系統發生未預期的錯誤，請稍後再試。"

_SERVICE_STATUS: dict[type[ServiceError], int] = {
    InvalidInputError: 400,
    NotFoundError: 404,
    ConflictError: 409,
    TooLargeError: 413,
    UnavailableError: 503,
}


class PermissionDeniedError(Exception):
    """角色或請求來源不允許此操作。"""

    def __init__(self, code: str, message: str) -> None:
        """記下錯誤代碼與訊息。"""
        super().__init__(message)
        self.code = code
        self.message = message


def _error(
    status: int, code: str, message: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    """組出統一格式的錯誤回應。"""
    body = ErrorResponse(error_code=code, message=message)
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


async def _service_error(request: Request, exc: ServiceError) -> Response:
    """依例外類別決定 HTTP 狀態；子類別沿用父類別的狀態。"""
    status = next(
        (_SERVICE_STATUS[c] for c in type(exc).__mro__ if c in _SERVICE_STATUS), 500
    )
    return _error(status, exc.code, exc.message)


async def _permission_error(request: Request, exc: PermissionDeniedError) -> Response:
    """權限錯誤一律 403。"""
    return _error(403, exc.code, exc.message)


async def _validation_error(
    request: Request, exc: RequestValidationError
) -> Response:
    """只回報欄位位置與原因，不回傳輸入內容。"""
    message = "；".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in exc.errors()
    )
    return _error(422, "VALIDATION_ERROR", message)


async def _http_error(request: Request, exc: HTTPException) -> Response:
    """框架的 HTTP 例外，保留原有的 headers。"""
    return _error(
        exc.status_code, f"HTTP_{exc.status_code}", str(exc.detail), exc.headers
    )


async def _internal_error(request: Request, exc: Exception) -> Response:
    """未預期的例外：內容只記入 log，回應固定訊息。"""
    logger.error("未處理的例外", exc_info=exc)
    return _error(500, "INTERNAL_ERROR", INTERNAL_ERROR_MESSAGE)


def register_error_handlers(app: FastAPI) -> None:
    """註冊所有錯誤處理器。"""
    app.add_exception_handler(ServiceError, _service_error)
    app.add_exception_handler(PermissionDeniedError, _permission_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _internal_error)
