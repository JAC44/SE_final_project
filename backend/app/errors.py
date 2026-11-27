"""錯誤代碼與統一的錯誤回應格式：{"error": {"code", "message"}}。"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.import_error import ImportError, ImportErrorCode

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
    "INTERNAL_ERROR": (500, "匯入時發生未預期的錯誤，請稍後再試"),
    # 子功能 3＋4：送出答案與結果確認（specs/004-answering-and-results/contracts/http-api.md）
    "STUDENT_ONLY": (403, "只有學生可以送出答案"),
    "ANSWERING_NOT_OPEN": (409, "搶答尚未開始，無法送出"),
    "ANSWERING_CLOSED": (409, "搶答已結束，無法送出"),
    "QUESTION_NOT_FOUND": (404, "題號不存在"),
    "ALREADY_SUBMITTED": (409, "本組已送出此題，不可修改"),
    "CELL_COUNT_MISMATCH": (422, "作答格數量不符，請重新整理後再送出"),
    "INCOMPLETE_ANSWER": (422, "第 {格號} 格尚未填寫"),
    "ANSWER_TOO_LONG": (422, "第 {格號} 格超過 200 字"),
    "DECISION_LOCKED": (409, "目前階段為「{階段}」，無法變更判定"),
    "GROUP_NOT_SUBMITTED": (422, "只能選擇有送出此題答案的組別"),
    # 子功能 5：匯出、寫回與重新開始（specs/005-export-and-restart/contracts/http-api.md）
    "RESULT_NOT_PUBLISHED": (409, "結果公布後才能匯出或寫回"),
    "WRITEBACK_IN_PROGRESS": (409, "已有寫回正在進行，請稍候"),
    "NOTHING_TO_WRITE": (409, "沒有需要寫回的題目（所有題目皆為無人答對）"),
    "RESTART_NOT_ALLOWED": (409, "只有搶答結束後才能重新開始"),
    "RESTART_BLOCKED": (409, "匯入或寫回進行中，請稍後再試"),
    "WRITEBACK_INTERNAL_ERROR": (500, "寫回時發生未預期的錯誤，未確認是否已寫入"),
}

# 匯入情境的錯誤（子功能 2）；訊息來自 specs/002-guided-notes-import/contracts/http-api.md。
# 同一代碼 PHASE_LOCKED 在組別情境與匯入情境使用不同訊息。
IMPORT_ERROR_TABLE: dict[ImportErrorCode, tuple[int, str]] = {
    ImportErrorCode.IMPORT_IN_PROGRESS: (409, "已有匯入正在進行，請稍候"),
    ImportErrorCode.PHASE_LOCKED: (409, "只有在「準備中」才能匯入題目"),
    ImportErrorCode.KEY_NOT_CONFIGURED: (503, "尚未設定服務帳戶金鑰，無法匯入"),
    ImportErrorCode.INVALID_LINK: (
        422,
        "連結格式不正確，請貼上 Google 試算表的網址或試算表 ID",
    ),
    ImportErrorCode.SPREADSHEET_NOT_FOUND: (404, "找不到此試算表，請確認連結是否正確"),
    ImportErrorCode.NOT_A_SPREADSHEET: (
        422,
        "此檔案不是 Google 試算表，請在 Google Sheets 中「檔案 → 另存為 Google 試算表」後，"
        "貼上新試算表的連結",
    ),
    ImportErrorCode.NO_ACCESS: (403, "沒有存取權限，請將試算表分享給服務帳戶並給予編輯權限"),
    ImportErrorCode.EDIT_PERMISSION_REQUIRED: (
        403,
        "需要編輯權限，請將服務帳戶的權限改為「編輯者」",
    ),
    ImportErrorCode.NO_QUESTIONS_FOUND: (
        422,
        "找不到題號，請確認表單有「題號」與「作答」表頭，或題號欄有 1、Q1、第1題 這類題號",
    ),
    ImportErrorCode.CONTENT_MISMATCH: (422, "表單內容不符，無法匯入"),
    ImportErrorCode.SHEETS_UNAVAILABLE: (503, "暫時無法連線到 Google Sheets，請稍後再試"),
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


def import_error_to_app_error(err: ImportError) -> AppError:
    """匯入錯誤 → 統一錯誤格式；訊息一律用固定文字，不轉傳 Google 原始內容。"""
    status, message = IMPORT_ERROR_TABLE[err.code]
    extra = dict(err.extra)
    if err.details:
        extra["details"] = list(err.details)
    return AppError(err.code.value, status, message, extra)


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
