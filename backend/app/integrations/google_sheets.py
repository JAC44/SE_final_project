"""GoogleSheetsGateway：真實版 SheetsGateway（contracts/sheets-gateway.md、research R1～R4）。

- 讀取：Sheets API v4 spreadsheets.get（標題、工作表、merges）＋ values.batchGet。
- 編輯權限：Drive API v3 files.get(capabilities/canEdit)。
- 每次呼叫建立新的 service（httplib2 非執行緒安全）；每個 HTTP 請求逾時 15 秒，不自動重試。
- 錯誤一律轉成固定的 ImportError，不轉傳 Google 原始訊息；日誌只記 HTTP 狀態與 reason，不含憑證。
"""

from __future__ import annotations

import json
import logging
from typing import Any

import google.auth.exceptions
import httplib2
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.domain.export import CellWrite, WriteOutcomeUnknown
from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.spreadsheet import GridRange, SheetGrid, SpreadsheetRef, SpreadsheetSnapshot
from app.integrations.service_account import ServiceAccountConfig

logger = logging.getLogger("app.google_sheets")

HTTP_TIMEOUT_SECONDS = 15
SPREADSHEET_MIME = "application/vnd.google-apps.spreadsheet"
_API_NAMES = {"sheets": "Google Sheets API", "drive": "Google Drive API"}
_API_DISABLED_REASONS = {"accessNotConfigured", "SERVICE_DISABLED"}
_RATE_LIMIT_REASONS = {"rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded"}
# 不屬於「HTTP 回應錯誤」的連線類例外（逾時、DNS、連線失敗、憑證換發失敗）
_NETWORK_ERRORS = (OSError, httplib2.HttpLib2Error, google.auth.exceptions.GoogleAuthError)


def _quote_sheet_name(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def _error_status_and_reasons(exc: HttpError) -> tuple[int, str | None, set[str]]:
    """取出 HTTP 狀態、Google 的 status 字串（如 PERMISSION_DENIED）與 reason 集合。內容只用於判斷，不外傳。"""
    status = int(getattr(exc.resp, "status", 0) or 0)
    google_status: str | None = None
    reasons: set[str] = set()
    try:
        body = json.loads(exc.content.decode("utf-8")) if exc.content else {}
        error = body.get("error", {}) if isinstance(body, dict) else {}
        if isinstance(error, dict):
            google_status = error.get("status")
            for item in error.get("errors", []) or []:
                if isinstance(item, dict) and item.get("reason"):
                    reasons.add(str(item["reason"]))
            for item in error.get("details", []) or []:
                if isinstance(item, dict) and item.get("reason"):
                    reasons.add(str(item["reason"]))
    except (ValueError, AttributeError, UnicodeDecodeError):
        pass
    return status, google_status, reasons


class GoogleSheetsGateway:
    def __init__(self, config: ServiceAccountConfig):
        self._config = config

    # ---- SheetsGateway ----

    def service_account_email(self) -> str | None:
        return self._config.email if self._config.configured else None

    def fetch_snapshot(self, ref: SpreadsheetRef) -> SpreadsheetSnapshot:
        self._require_key()
        sheets, _ = self._build_services()
        try:
            meta = (
                sheets.spreadsheets()
                .get(
                    spreadsheetId=ref.spreadsheet_id,
                    fields=(
                        "spreadsheetId,properties.title,"
                        "sheets(properties(sheetId,title,index,sheetType),merges)"
                    ),
                )
                .execute()
            )
            grids_meta = [
                s
                for s in meta.get("sheets", [])
                if s.get("properties", {}).get("sheetType", "GRID") == "GRID"
            ]
            values_by_sheet: list[list[list[Any]]] = []
            if grids_meta:
                ranges = [_quote_sheet_name(s["properties"]["title"]) for s in grids_meta]
                batch = (
                    sheets.spreadsheets()
                    .values()
                    .batchGet(
                        spreadsheetId=ref.spreadsheet_id,
                        ranges=ranges,
                        valueRenderOption="FORMATTED_VALUE",
                        majorDimension="ROWS",
                    )
                    .execute()
                )
                values_by_sheet = [vr.get("values", []) for vr in batch.get("valueRanges", [])]
        except HttpError as exc:
            raise self._map_http_error(exc, "sheets") from None
        except _NETWORK_ERRORS as exc:
            raise self._unavailable(exc) from None

        grids: list[SheetGrid] = []
        for i, sheet in enumerate(grids_meta):
            props = sheet["properties"]
            merges = [
                GridRange(
                    m.get("startRowIndex", 0),
                    m.get("endRowIndex", 0),
                    m.get("startColumnIndex", 0),
                    m.get("endColumnIndex", 0),
                )
                for m in sheet.get("merges", [])
            ]
            values = values_by_sheet[i] if i < len(values_by_sheet) else []
            grids.append(SheetGrid(props["title"], props.get("index", i), values, merges))
        title = meta.get("properties", {}).get("title", "")
        return SpreadsheetSnapshot(ref.spreadsheet_id, title, grids)

    def ensure_editable(self, ref: SpreadsheetRef) -> None:
        self._require_key()
        _, drive = self._build_services()
        try:
            info = (
                drive.files()
                .get(
                    fileId=ref.spreadsheet_id,
                    fields="mimeType,capabilities/canEdit",
                    supportsAllDrives=True,
                )
                .execute()
            )
        except HttpError as exc:
            raise self._map_http_error(exc, "drive") from None
        except _NETWORK_ERRORS as exc:
            raise self._unavailable(exc) from None
        if info.get("mimeType") != SPREADSHEET_MIME:
            raise ImportError(ImportErrorCode.NOT_A_SPREADSHEET)
        if not info.get("capabilities", {}).get("canEdit", False):
            raise ImportError(
                ImportErrorCode.EDIT_PERMISSION_REQUIRED,
                extra={"serviceAccountEmail": self.service_account_email()},
            )

    def write_values(self, ref: SpreadsheetRef, writes: list[CellWrite]) -> None:
        """一次 values.batchUpdate 寫入全部儲存格，valueInputOption = RAW（不解析輸入、不加任何單引號）。

        HTTP 錯誤回應 → 未寫入任何儲存格（轉成 ImportError）；連線類例外 → 請求可能已送達，拋 WriteOutcomeUnknown。
        不自動重試；日誌只記 HTTP 狀態與 reason，不記金鑰、路徑與寫入內容。
        """
        self._require_key()
        sheets, _ = self._build_services()
        body = {
            "valueInputOption": "RAW",
            "data": [
                {"range": f"{_quote_sheet_name(w.sheet_name)}!{w.cell}", "values": [[w.text]]}
                for w in writes
            ],
        }
        try:
            sheets.spreadsheets().values().batchUpdate(
                spreadsheetId=ref.spreadsheet_id, body=body
            ).execute()
        except HttpError as exc:
            raise self._map_write_http_error(exc) from None
        except _NETWORK_ERRORS as exc:
            logger.warning("寫入時連線中斷，結果不明：%s", type(exc).__name__)
            raise WriteOutcomeUnknown() from None

    # ---- 內部 ----

    def _map_write_http_error(self, exc: HttpError) -> ImportError:
        status, google_status, reasons = _error_status_and_reasons(exc)
        logger.warning(
            "Google Sheets API 寫入回應錯誤：HTTP %s status=%s reason=%s",
            status,
            google_status,
            ",".join(sorted(reasons)) or "-",
        )
        email = {"serviceAccountEmail": self.service_account_email()}
        if status == 403 and reasons & _API_DISABLED_REASONS:
            name = _API_NAMES["sheets"]
            return ImportError(
                ImportErrorCode.SHEETS_UNAVAILABLE,
                details=[f"{name} 尚未啟用，請在 Google Cloud 專案中啟用 {name}"],
            )
        if status == 404:
            return ImportError(ImportErrorCode.SPREADSHEET_NOT_FOUND)
        if status == 403 and not reasons & _RATE_LIMIT_REASONS:
            # 寫回前才剛成功讀過這份試算表：PERMISSION_DENIED 代表「讀得到、寫不了」＝只有檢視權限
            if google_status == "PERMISSION_DENIED":
                return ImportError(ImportErrorCode.EDIT_PERMISSION_REQUIRED, extra=email)
            return ImportError(ImportErrorCode.NO_ACCESS, extra=email)
        return ImportError(ImportErrorCode.SHEETS_UNAVAILABLE)

    def _require_key(self) -> None:
        if not self._config.configured:
            raise ImportError(ImportErrorCode.KEY_NOT_CONFIGURED)

    def _build_services(self) -> tuple[Any, Any]:
        """每次呼叫建立新的 service；測試會以 monkeypatch 替換此方法。"""
        credentials = self._config.get_credentials()

        def http() -> AuthorizedHttp:
            return AuthorizedHttp(credentials, http=httplib2.Http(timeout=HTTP_TIMEOUT_SECONDS))

        sheets = build("sheets", "v4", http=http(), static_discovery=True, cache_discovery=False)
        drive = build("drive", "v3", http=http(), static_discovery=True, cache_discovery=False)
        return sheets, drive

    def _unavailable(self, exc: BaseException, details: list[str] | None = None) -> ImportError:
        logger.warning("無法連線到 Google API：%s", type(exc).__name__)
        return ImportError(ImportErrorCode.SHEETS_UNAVAILABLE, details=details)

    def _map_http_error(self, exc: HttpError, api: str) -> ImportError:
        status, google_status, reasons = _error_status_and_reasons(exc)
        logger.warning(
            "Google %s API 回應錯誤：HTTP %s status=%s reason=%s",
            api,
            status,
            google_status,
            ",".join(sorted(reasons)) or "-",
        )
        if status == 403 and reasons & _API_DISABLED_REASONS:
            name = _API_NAMES[api]
            return ImportError(
                ImportErrorCode.SHEETS_UNAVAILABLE,
                details=[f"{name} 尚未啟用，請在 Google Cloud 專案中啟用 {name}"],
            )
        if api == "sheets":
            if status == 404:
                return ImportError(ImportErrorCode.SPREADSHEET_NOT_FOUND)
            if status == 403 and not reasons & _RATE_LIMIT_REASONS:
                return ImportError(
                    ImportErrorCode.NO_ACCESS,
                    extra={"serviceAccountEmail": self.service_account_email()},
                )
            if status == 400 and google_status == "FAILED_PRECONDITION":
                return ImportError(ImportErrorCode.NOT_A_SPREADSHEET)
        return ImportError(ImportErrorCode.SHEETS_UNAVAILABLE)
