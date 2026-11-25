# WebSocket Contract: 子功能 2

沿用子功能 1 的 `/ws` 通道與認證、關閉碼（`specs/001-login-group-phase-sync/contracts/websocket.md`）。本子功能只新增一種伺服器推送訊息。

## `questions_updated`（**只送給老師連線**，FR-020）

匯入成功、題庫已取代後送出，讓所有老師分頁 2 秒內更新題號清單。

```json
{ "type": "questions_updated", "summary": { "...": "ImportSummary，格式同 http-api.md" } }
```

- 學生連線**不會**收到此訊息，學生的 `snapshot` 也不含任何題目資訊。
- **[由 003 修訂](../003-question-descriptions/contracts/changes-to-002.md)**：`summary` 依新版 `ImportSummary` 含各作答格的題目敘述（`answerCellDetails`）與敘述欄（`descriptionColumn`）；接收對象仍只有老師，學生不會收到任何敘述。
- **[由 005 修訂](../../005-export-and-restart/contracts/websocket.md)（D6）**：老師重新開始時送 `{ "type": "questions_updated", "summary": null }`（只送老師），表示題庫已清空；前端收到 `null` 須清空 `questions` 狀態。
- 匯入失敗時不送出（題庫未改變）。
- 老師 `snapshot` 不變；新開的老師分頁以 `GET /api/questions/import-status` 取得目前題庫。

## 前端處理

- `PhaseSyncClient` 將 `questions_updated` 分派給 `SessionProvider`，更新 `questions` 狀態；`QuestionImportPanel` 依此重新顯示摘要。
- 未知的 `type` 一律忽略（子功能 1 既有規則）。
