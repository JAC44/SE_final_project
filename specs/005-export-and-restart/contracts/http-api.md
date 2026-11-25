# HTTP API Contract: 子功能 5

沿用子功能 1 的約定：`Authorization: Bearer <sessionToken>`（不使用 Cookie）、錯誤格式 `{"error": {"code", "message", ...}}`、JSON camelCase。
所有端點只限老師：學生 403 `FORBIDDEN`、無效身分 401 `UNAUTHENTICATED`。

## 新增錯誤代碼

| `code` | 狀態 | 訊息原文 | 額外欄位 |
|--------|------|----------|----------|
| `RESULT_NOT_PUBLISHED` | 409 | 結果公布後才能匯出或寫回 | `phase` |
| `WRITEBACK_IN_PROGRESS` | 409 | 已有寫回正在進行，請稍候 | |
| `NOTHING_TO_WRITE` | 409 | 沒有需要寫回的題目（所有題目皆為無人答對） | |
| `RESTART_NOT_ALLOWED` | 409 | 只有搶答結束後才能重新開始 | `phase` |
| `RESTART_BLOCKED` | 409 | 匯入或寫回進行中，請稍後再試 | |
| `WRITEBACK_INTERNAL_ERROR` | 500 | 寫回時發生未預期的錯誤，未確認是否已寫入 | |

## `GET /api/results/export.csv`

- 階段不是「結果已公布」→ 409 `RESULT_NOT_PUBLISHED`。
- 200：本體為 CSV 位元組（格式見 data-model.md「輸出規則」與 [csv-format.md](./csv-format.md)）。標頭：

```text
Content-Type: text/csv; charset=utf-8
Content-Disposition: attachment; filename="quiz-results_20261125-143005.csv"; filename*=UTF-8''%E6%90%B6%E7%AD%94%E7%B5%90%E6%9E%9C_20261125-143005.csv
Cache-Control: no-store
```

- 在持有 `activity_lock` **取得確認結果快照時**記錄 `csvExportedAt`，接著鎖外組檔並推送老師 view；可與其他匯出、寫回同時進行。

## `GET /api/writeback/plan`

- 階段不是「結果已公布」→ 409 `RESULT_NOT_PUBLISHED`。
- 會讀取試算表目前內容（不持鎖）；讀取失敗時回 200 並在 `readError` 提供錯誤代碼與訊息，`cells[].currentText` 為 `null`（仍可顯示計畫）。
- 200：

```json
{
  "spreadsheetTitle": "計算機概論基礎 學習單",
  "questionCount": 3, "cellCount": 4, "overwriteCount": 2,
  "lastWrittenAt": null,
  "cells": [
    { "questionNumber": "1", "cellIndex": 1, "location": "學習單!G5", "answer": "CPU", "currentText": "（1）" },
    { "questionNumber": "1", "cellIndex": 2, "location": "學習單!G6", "answer": "作業系統", "currentText": null }
  ],
  "skippedQuestions": ["4"],
  "readError": null
}
```

## `POST /api/writeback`

- 開始前被拒（HTTP 錯誤，不寫入、不推送）：
  - 階段不是「結果已公布」→ 409 `RESULT_NOT_PUBLISHED`；
  - 已有寫回進行中 → 409 `WRITEBACK_IN_PROGRESS`；
  - 沒有任何勝出題目 → 409 `NOTHING_TO_WRITE`。
- 開始後一律 200，本體為 `WritebackResult`（成功、失敗或中斷），同時推送給所有老師分頁：

```json
{
  "finishedAt": "2026-11-25T06:31:12Z",
  "status": "FAILED",
  "questionCount": 3, "cellCount": 4,
  "writtenCells": [], "unwrittenCells": ["學習單!G5", "學習單!G6", "學習單!G8", "學習單!G11"],
  "errorCode": "LAYOUT_CHANGED",
  "message": "試算表版面已改變，未寫入任何儲存格。請恢復版面後再試",
  "serviceAccountEmail": null,
  "mismatches": [ { "questionNumber": "2", "reason": "題號位置改變" } ]
}
```

| `status` | `errorCode` | `message` 原文 |
|----------|-------------|----------------|
| `SUCCEEDED` | `null` | 已寫回 {題數} 題、{格數} 個儲存格 |
| `FAILED` | `KEY_NOT_CONFIGURED` | 尚未設定服務帳戶金鑰，未寫入任何儲存格 |
| `FAILED` | `SPREADSHEET_NOT_FOUND` | 找不到此試算表，未寫入任何儲存格 |
| `FAILED` | `NO_ACCESS` | 沒有存取權限，請將試算表分享給服務帳戶並給予編輯權限；未寫入任何儲存格 |
| `FAILED` | `EDIT_PERMISSION_REQUIRED` | 需要編輯權限，請將服務帳戶的權限改為「編輯者」；未寫入任何儲存格 |
| `FAILED` | `LAYOUT_CHANGED` | 試算表版面已改變，未寫入任何儲存格。請恢復版面後再試 |
| `FAILED` | `SHEETS_UNAVAILABLE` | 暫時無法連線到 Google Sheets，未寫入任何儲存格，請稍後再試 |
| `INTERRUPTED` | `WRITE_INTERRUPTED` | 寫入過程中斷，無法確認全部完成。已確認寫入 {n} 格、未確認 {m} 格，請再按一次寫回 |
| `INTERRUPTED` | `WRITEBACK_INTERNAL_ERROR` | 寫回時發生未預期的錯誤，未確認是否已寫入 |

- **非預期例外**：寫回第二段發生非預期例外時，HTTP 回 500 `WRITEBACK_INTERNAL_ERROR`（錯誤格式，訊息如上，不含例外內容）；
  同時 `lastWriteback` 記錄為 `status: INTERRUPTED`、`errorCode: WRITEBACK_INTERNAL_ERROR`、`writtenCells: []`、`unwrittenCells` 為全部（結果不明，不重讀），
  「寫回進行中」旗標清除，並推送給所有老師分頁（老師可再寫回一次）。

訊息不含金鑰內容、金鑰路徑、試算表 ID 或 Google 原始錯誤；`serviceAccountEmail` 只在 `NO_ACCESS`、`EDIT_PERMISSION_REQUIRED` 提供。

### Google 403 的對應規則（寫入時；實作於 `google_sheets.py::_map_write_http_error`）

寫回在寫入前**才剛成功讀過這份試算表**（`ensure_editable`、`fetch_snapshot`），所以寫入階段的 403 代表「讀得到、寫不了」：

| Google 回應 | 對應 |
|-------------|------|
| 403 且 `error.status == "PERMISSION_DENIED"` | `EDIT_PERMISSION_REQUIRED`（視為只有檢視權限） |
| 其他 403（且不是 API 未啟用、不是限流） | `NO_ACCESS` |
| 403 且原因為 API 未啟用 | `SHEETS_UNAVAILABLE`（附啟用提示） |
| 404 | `SPREADSHEET_NOT_FOUND` |
| 429、5xx、其餘 | `SHEETS_UNAVAILABLE` |

> ⚠️ **此對應是依「寫回前剛成功讀過」推定的規則，Google 實際回應的 `error.status` 必須由人工驗證確認**（manual-verification.md／quickstart.md 的 M10 與 M17：把服務帳戶改為檢視者後寫回，須顯示「需要編輯權限」、未寫入任何格子）。若實測不符，以實測為準並修訂本表與 `google_sheets.py`。

## `GET /api/writeback/status`

- 200：`{ "inProgress": false, "last": <WritebackResult 或 null>, "csvExportedAt": "…或 null" }`（任何階段皆可查詢；重新開始後為初始值）。

## `POST /api/activity/phase/restart`

- 階段為準備中或搶答中 → 409 `RESTART_NOT_ALLOWED`（附 `phase`）。
- 匯入或寫回進行中 → 409 `RESTART_BLOCKED`。
- 200：`{ "accepted": true, "phase": "PREPARING" }`（沿用 `PhaseChangeResponse`）。
- 兩個老師分頁同時呼叫：只執行一次，另一個收到 `RESTART_NOT_ALLOWED`（`phase: "PREPARING"`）。
- 推送順序見 [websocket.md](./websocket.md)。

## 既有端點的變更

| 端點 | 變更 |
|------|------|
| `GET /api/questions/import-status` | 重新開始後 `current` 為 `null`（題庫已清空） |
| `GET /api/view` | 老師 RESULT_PUBLISHED view 在**有匯出或寫回紀錄、或寫回進行中**時才含 `export` 區塊（缺少視為預設值，見 websocket.md）；重新開始後依新階段投影 |
| 其餘 | 不變；學生 token 在重新開始後仍有效 |
