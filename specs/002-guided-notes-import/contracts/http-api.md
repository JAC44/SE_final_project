# HTTP API Contract: 子功能 2

沿用子功能 1 的共通規則（`specs/001-login-group-phase-sync/contracts/http-api.md`）：JSON、`Authorization: Bearer <sessionToken>`、
錯誤格式 `{"error": {"code", "message", ...}}`。本子功能新增 `/api/questions` 前綴下的兩個端點，皆需**老師 token**（`require_teacher`；
學生 → 403 `FORBIDDEN`，無 token → 401 `UNAUTHENTICATED`）。

## 共用型別

`ImportSummary`：

```json
{
  "title": "計算機概論基礎 學習單",
  "questionCount": 4,
  "answerCellCount": 6,
  "questions": [
    { "number": "1", "answerCells": ["學習單!G5", "學習單!G6"] },
    { "number": "2", "answerCells": ["學習單!G8", "學習單!G9"] },
    { "number": "3", "answerCells": ["學習單!G11"] },
    { "number": "4", "answerCells": ["學習單!G13"] }
  ],
  "layouts": [
    { "sheetName": "學習單", "headerRow": 4, "numberColumn": "B", "answerColumn": "G", "detectedBy": "HEADER" }
  ],
  "importedAt": "2026-11-23T09:30:00Z"
}
```

- `headerRow` 為畫面用的 1 起算列號（備援時為 `null`）；欄以字母表示。
- 不含試算表 ID、題目敘述或任何憑證資訊。

> **[由 003 修訂](../003-question-descriptions/contracts/changes-to-002.md)**：`questions[]` 新增 `answerCellDetails`（`{cell, description, descriptionTruncated}`），`layouts[]` 新增 `descriptionColumn`；
> `ImportSummary` 因此**含各作答格的題目敘述**（純文字，只給老師），不再適用上一行「不含題目敘述」。既有欄位、端點與錯誤不變。
> 新版範例見 `specs/003-question-descriptions/contracts/http-api.md`。

## GET `/api/questions/import-status`

進入匯入畫面時取得服務帳戶資訊與目前題庫（User Story 3）。

200：

```json
{
  "serviceAccount": {
    "configured": true,
    "email": "quiz-importer@example-project.iam.gserviceaccount.com",
    "setupHint": "請將試算表分享給此 email，並給予「編輯者」權限"
  },
  "current": null,
  "importInProgress": false
}
```

- 未設定金鑰時：`"configured": false`、`"email": null`、`setupHint` 為「尚未設定服務帳戶金鑰，無法匯入。請將金鑰檔放在 repo 以外的位置，
  設定環境變數 GOOGLE_APPLICATION_CREDENTIALS 為其路徑後重新啟動後端。（原因：{problem}）」。此端點仍回 200。
- `current` 為 `ImportSummary` 或 `null`。

## POST `/api/questions/import`

Request：`{ "source": "https://docs.google.com/spreadsheets/d/1AbC.../edit#gid=0" }`（連結或試算表 ID）

200：`ImportSummary`，並在回應前對所有老師連線推送 `questions_updated`（[websocket.md](./websocket.md)）。

錯誤（全有或全無：任何錯誤皆不改變題庫）：

| code | HTTP | message（前端直接顯示） | 額外欄位 |
|------|------|-------------------------|----------|
| `IMPORT_IN_PROGRESS` | 409 | 已有匯入正在進行，請稍候 | |
| `PHASE_LOCKED` | 409 | 只有在「準備中」才能匯入題目 | `phase` |
| `KEY_NOT_CONFIGURED` | 503 | 尚未設定服務帳戶金鑰，無法匯入 | `setupHint` |
| `INVALID_LINK` | 422 | 連結格式不正確，請貼上 Google 試算表的網址或試算表 ID | `acceptableFormats`（字串陣列） |
| `SPREADSHEET_NOT_FOUND` | 404 | 找不到此試算表，請確認連結是否正確 | |
| `NOT_A_SPREADSHEET` | 422 | 此檔案不是 Google 試算表，請在 Google Sheets 中「檔案 → 另存為 Google 試算表」後，貼上新試算表的連結 | |
| `NO_ACCESS` | 403 | 沒有存取權限，請將試算表分享給服務帳戶並給予編輯權限 | `serviceAccountEmail` |
| `EDIT_PERMISSION_REQUIRED` | 403 | 需要編輯權限，請將服務帳戶的權限改為「編輯者」 | `serviceAccountEmail` |
| `NO_QUESTIONS_FOUND` | 422 | 找不到題號，請確認表單有「題號」與「作答」表頭，或題號欄有 1、Q1、第1題 這類題號 | |
| `CONTENT_MISMATCH` | 422 | 表單內容不符，無法匯入 | `details`（字串陣列，例如 `"學習單!B7：題號 2 重複（另見 學習單!B5）"`） |
| `SHEETS_UNAVAILABLE` | 503 | 暫時無法連線到 Google Sheets，請稍後再試 | `details`（例如需啟用的 API 名稱） |

- 檢查順序：`IMPORT_IN_PROGRESS` → `PHASE_LOCKED`（前置）→ `KEY_NOT_CONFIGURED` → `INVALID_LINK` → Google 讀取相關錯誤 → 解析錯誤 →
  `PHASE_LOCKED`（取得 `activity_lock` 後再次確認）。
- 非預期的伺服器錯誤回 500 `{"error": {"code": "INTERNAL_ERROR", "message": "匯入時發生未預期的錯誤，請稍後再試"}}`，且「匯入進行中」已解除。
- 所有回應（成功與失敗）**不得**含服務帳戶金鑰內容，也不轉傳 Google 原始錯誤訊息。
- 子功能 1 的組別修改端點的 `PHASE_LOCKED` 訊息維持「只有在「準備中」才能修改組別代碼」；同一代碼依情境使用不同訊息。

## 子功能 1 端點的行為變更

- `POST /api/activity/phase/open-answering`：`NO_QUESTIONS` 的判斷改為 `QuestionBank.get_question_count() == 0`（未曾成功匯入）。合約不變。
- 移除環境變數 `VIBE_DEV_QUESTION_COUNT`（不影響任何 API 合約）。
