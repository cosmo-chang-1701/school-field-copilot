"""服務層例外。

職責：定義與傳輸層無關的錯誤，供 FastAPI 與 MCP server 共用。
實作里程碑：M2
"""


class ServiceError(Exception):
    """服務層錯誤基底：code 供程式判斷，message 供使用者閱讀。"""

    def __init__(self, code: str, message: str) -> None:
        """記下錯誤代碼與訊息。"""
        super().__init__(message)
        self.code = code
        self.message = message


class InvalidInputError(ServiceError, ValueError):
    """輸入內容不符要求。"""


class NotFoundError(ServiceError):
    """找不到指定的資料。"""


class ConflictError(ServiceError):
    """與目前資料狀態衝突。"""


class TooLargeError(ServiceError):
    """內容超過上限。"""


class UnavailableError(ServiceError):
    """相依資源暫時無法使用。"""
