"""匯入錯誤。名稱 ImportError 與內建例外同名，依類別圖（sf2-class.puml）保留；請以模組路徑匯入。"""

from enum import Enum


class ImportErrorCode(str, Enum):
    INVALID_LINK = "INVALID_LINK"
    SPREADSHEET_NOT_FOUND = "SPREADSHEET_NOT_FOUND"
    NOT_A_SPREADSHEET = "NOT_A_SPREADSHEET"
    NO_ACCESS = "NO_ACCESS"
    EDIT_PERMISSION_REQUIRED = "EDIT_PERMISSION_REQUIRED"
    NO_QUESTIONS_FOUND = "NO_QUESTIONS_FOUND"
    CONTENT_MISMATCH = "CONTENT_MISMATCH"
    SHEETS_UNAVAILABLE = "SHEETS_UNAVAILABLE"
    KEY_NOT_CONFIGURED = "KEY_NOT_CONFIGURED"
    PHASE_LOCKED = "PHASE_LOCKED"
    IMPORT_IN_PROGRESS = "IMPORT_IN_PROGRESS"


# INVALID_LINK 回應的 acceptableFormats
ACCEPTABLE_FORMATS = [
    "https://docs.google.com/spreadsheets/d/<試算表 ID>/edit",
    "https://drive.google.com/open?id=<試算表 ID>",
    "試算表 ID（至少 20 個英數字、底線或連字號）",
]


class ImportError(Exception):  # noqa: A001 - 與類別圖同名
    """匯入失敗。details 為逐條原因；extra 為額外欄位（例如 serviceAccountEmail、setupHint）。"""

    def __init__(
        self,
        code: ImportErrorCode,
        details: list[str] | None = None,
        extra: dict | None = None,
    ):
        super().__init__(code.value)
        self.code = code
        self.details: list[str] = list(details or [])
        self.extra: dict = dict(extra or {})

    def __repr__(self) -> str:
        return f"ImportError({self.code.value!r}, details={len(self.details)})"
