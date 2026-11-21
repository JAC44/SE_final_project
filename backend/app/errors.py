"""錯誤代碼與統一的錯誤回應格式：{"error": {"code", "message"}}。"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# code -> (HTTP 狀態, 訊息原文)；訊息來自 contracts/http-api.md
ERROR_TABLE: dict[str, tuple[int, str]] = {
    "INVALID_CREDENTIALS": (401, "帳號或密碼錯誤"),
    "UNAUTHENTICATED": (401, "連線已失效，請重新登入或加入"),
    "FORBIDDEN": (403, "只有老師可以執行此操作"),
    "EMPTY_GROUP_CODE": (422, "請輸入組別代碼"),
    "GROUP_NOT_FOUND": (404, "組別代碼不存在，請確認後重新輸入"),
    "NO_QUESTIONS": (409, "尚未匯入題目，無法開啟搶答"),
    "INVALID_TRANSITION": (409, "目前階段為「{階段}」，無法執行此操作"),
    "PHASE_LOCKED": (409, "只有在「準備中」才能修改組別代碼"),
    "INVALID_GROUP_CODE": (422, "組別代碼不可空白，且長度不可超過 32 字"),
    "DUPLICATE_GROUP_CODE": (409, "組別代碼已存在"),
}


class AppError(Exception):
    def __init__(self, code: str, status: int, message: str, extra: dict | None = None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.message = message
        self.extra = extra or {}

    @classmethod
    def of(cls, code: str, extra: dict | None = None, **fmt: str) -> "AppError":
        status, template = ERROR_TABLE[code]
        message = template.format(**fmt) if fmt else template
        return cls(code, status, message, extra)

    def body(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, **self.extra}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(status_code=exc.status, content=exc.body())

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "請求內容格式不正確"}},
        )
