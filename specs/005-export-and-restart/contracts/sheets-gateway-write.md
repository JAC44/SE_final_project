# SheetsGateway Contract（寫入擴充）：子功能 5

沿用 `specs/002-guided-notes-import/contracts/sheets-gateway.md`（`service_account_email`、`fetch_snapshot`、`ensure_editable`），本文件只列新增。
所有方法為同步，由服務以 `anyio.to_thread.run_sync` 在執行緒中呼叫，**呼叫期間不持有 `activity_lock`**。

## `write_values(ref: SpreadsheetRef, writes: list[CellWrite]) -> None`

| 項目 | 規則 |
|------|------|
| 請求 | 一次 `spreadsheets.values.batchUpdate`；`valueInputOption = "RAW"`；每格一個 `ValueRange`：`range = "'工作表'!A1"`（工作表名稱內的 `'` 重複）、`values = [[text]]` |
| 成功 | 回傳 `None`；全部儲存格已寫入 |
| HTTP 錯誤回應 | 視為未寫入任何儲存格；轉為 `ImportError`：404 → `SPREADSHEET_NOT_FOUND`；403 且 Google `status == PERMISSION_DENIED`（寫入前剛成功讀過，視為只有檢視）→ `EDIT_PERMISSION_REQUIRED`；其他 403 → `NO_ACCESS`；429、5xx → `SHEETS_UNAVAILABLE`（規則見 http-api.md「Google 403 的對應規則」；**Google 實際行為須由人工驗證確認**） |
| 連線類例外（逾時、連線中斷、DNS） | 拋出 `WriteOutcomeUnknown`（請求可能已送達，結果不明） |
| 金鑰未設定 | `KEY_NOT_CONFIGURED`（不送出請求） |
| 逾時 | 沿用每個 HTTP 請求 15 秒；不自動重試 |
| 日誌 | 只記 HTTP 狀態與 reason；不記金鑰、路徑、寫入內容 |

## FakeSheetsGateway（測試用）

| 能力 | 行為 |
|------|------|
| 可變狀態 | `fetch_snapshot` 反映所有已套用的寫入與版面變更 |
| 批次原子性 | `write_values` 先驗證全部目標工作表存在，再在同一把 `threading.Lock` 內一次套用；驗證失敗不套用任何一格 |
| RAW | 寫入的值一律保存為字串（`"001"`、`"=SUM(A1)"` 原樣） |
| 失敗模式 | `deny_edit`、`missing`、`no_access`、`unavailable`、`interrupt_before_apply`、`interrupt_after_apply`、`fail_reread`（一次性或持續） |
| 版面變更 | `insert_rows(sheet, at, n)`、`delete_rows(sheet, at, n)`、`set_cell(sheet, a1, value)`、`delete_sheet(name)` |
| 觀察 | `writes_log`：每次 `write_values` 的請求內容（未套用的也記錄並標註） |
