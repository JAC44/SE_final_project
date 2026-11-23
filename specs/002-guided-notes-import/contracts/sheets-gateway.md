# Internal Contract: SheetsGateway（真實版與假版共同遵守）

`SheetsGateway` 是唯一接觸 Google API 的介面（類別圖 `SheetsGateway`），以 Python `Protocol` 定義。所有方法皆為**同步**，
由 `GuidedNotesImportService` 透過 `anyio.to_thread.run_sync` 呼叫（research R4）。

```text
class SheetsGateway(Protocol):
    def service_account_email(self) -> str | None
    def fetch_snapshot(self, ref: SpreadsheetRef) -> SpreadsheetSnapshot
    def ensure_editable(self, ref: SpreadsheetRef) -> None
```

| 方法 | 成功 | 失敗時拋出 `ImportError` |
|------|------|--------------------------|
| `service_account_email()` | 服務帳戶 email；未設定時 `None` | 不拋出 |
| `fetch_snapshot(ref)` | `SpreadsheetSnapshot`（[data-model.md](../data-model.md)） | `KEY_NOT_CONFIGURED`、`SPREADSHEET_NOT_FOUND`、`NO_ACCESS`、`NOT_A_SPREADSHEET`、`SHEETS_UNAVAILABLE` |
| `ensure_editable(ref)` | 無回傳 | `KEY_NOT_CONFIGURED`、`EDIT_PERMISSION_REQUIRED`、`NOT_A_SPREADSHEET`、`SHEETS_UNAVAILABLE` |

## 快照必須符合的 Sheets API 特性（假版也必須模擬）

1. `values` 每列尾端的空白儲存格省略；中間的空白列為 `[]`；尾端的空白列整列省略。
2. 儲存格值可能是字串或數字（假版可設定 `numbers="string"` 或 `"number"`；`"number"` 時整數題號可能為 `1` 或 `1.0`）。
3. 合併範圍只放在 `merges`，座標 **0 起算、結束不含**；合併範圍內只有左上角有值。
4. 所有工作表（含隱藏）都在 `sheets` 中，依工作表順序排列。

## 真實版：`GoogleSheetsGateway`（`backend/app/integrations/google_sheets.py`）

- 憑證來自 `ServiceAccountConfig`（環境變數 `GOOGLE_APPLICATION_CREDENTIALS`），scopes：`spreadsheets`、`drive.metadata.readonly`。
- `fetch_snapshot`：`spreadsheets.get`（標題、工作表屬性、`merges`）＋ `spreadsheets.values.batchGet`（`FORMATTED_VALUE`、`ROWS`）。
- `ensure_editable`：Drive v3 `files.get(fields="mimeType,capabilities/canEdit", supportsAllDrives=true)`。
- 每次 HTTP 請求逾時 15 秒；錯誤對應見 research R3。
- 不記錄、不回傳金鑰內容；日誌只記錄 HTTP 狀態與 reason。
- 不納入自動測試（需要網路與真實金鑰）；以 quickstart 的人工驗證步驟涵蓋。

## 假版：`FakeSheetsGateway`（`backend/tests/fakes/fake_sheets_gateway.py`）

- `FakeSheetsGateway.from_xlsx(path, numbers="string")`：以 openpyxl 讀取 `specs/002-guided-notes-import/samples/*.xlsx` 並依上述 4 點轉換。
- `FakeSheetsGateway.from_rows(title, sheets=[(name, rows, merges)])`：以程式建立測試表單（`merges` 用 A1 範圍字串，例如 `"B5:B6"`，由假版轉成 0 起算座標）。
- 可設定的行為：
  - `email`（預設 `fake-importer@test.invalid`；`None` 表示未設定金鑰）；
  - `fail_on_fetch=<ImportErrorCode>`、`fail_on_edit_check=<ImportErrorCode>`、`can_edit=False`；
  - `raise_unexpected=True`：`fetch_snapshot` 拋出 `RuntimeError`（測試「匯入進行中」旗標在非預期例外後仍解除）；
  - `gate: threading.Event | None`：`fetch_snapshot` 開始後等待 gate 才回傳（測試同時匯入與鎖的競態）；
  - `calls`：記錄被呼叫的方法與參數，供測試斷言（例如失敗時從未呼叫 `ensure_editable`）。
- 不連網、不需要金鑰；`openpyxl` 只在後端 dev 相依中。
