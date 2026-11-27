"""SheetsGateway：唯一接觸 Google API 的介面（contracts/sheets-gateway.md）。

所有方法皆為同步，由匯入服務以 anyio.to_thread.run_sync 在執行緒中呼叫。
失敗一律拋出 app.domain.import_error.ImportError。
"""

from typing import Protocol

from app.domain.export import CellWrite
from app.domain.spreadsheet import SpreadsheetRef, SpreadsheetSnapshot


class SheetsGateway(Protocol):
    def service_account_email(self) -> str | None:
        """服務帳戶 email；未設定金鑰時為 None。不拋出例外。"""
        ...

    def fetch_snapshot(self, ref: SpreadsheetRef) -> SpreadsheetSnapshot:
        """讀取整份試算表。拋出 KEY_NOT_CONFIGURED、SPREADSHEET_NOT_FOUND、NO_ACCESS、
        NOT_A_SPREADSHEET、SHEETS_UNAVAILABLE。"""
        ...

    def ensure_editable(self, ref: SpreadsheetRef) -> None:
        """確認服務帳戶有編輯權限且檔案是原生試算表。拋出 KEY_NOT_CONFIGURED、
        EDIT_PERMISSION_REQUIRED、NOT_A_SPREADSHEET、SHEETS_UNAVAILABLE。"""
        ...

    def write_values(self, ref: SpreadsheetRef, writes: list[CellWrite]) -> None:
        """一次批次寫入全部儲存格（RAW）。HTTP 錯誤回應 → ImportError（未寫入任何儲存格）；
        連線類例外 → WriteOutcomeUnknown（請求可能已送達，結果不明）。子功能 5 新增。"""
        ...
