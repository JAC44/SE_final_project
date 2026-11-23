# WebSocket Contract: 子功能 2 補充（題目敘述）

沿用 `/ws` 通道與 `specs/002-guided-notes-import/contracts/websocket.md`。訊息種類與接收對象不變。

## `questions_updated`（只送老師連線）

```json
{ "type": "questions_updated", "summary": { "...": "ImportSummary，新版格式見 http-api.md（含 answerCellDetails 與 descriptionColumn）" } }
```

- 匯入成功、題庫取代後送出；所有老師分頁 2 秒內顯示含敘述的新題號清單（spec FR-011）。
- **學生連線不會收到**此訊息；學生的 `snapshot`、`phase_changed` 及任何學生 API 回應都不含題號、作答格或敘述（spec FR-012）。
- 匯入失敗時不送出（不變）。

## 前端處理

- `PhaseSyncClient` → `SessionProvider.setQuestions(summary)`（不變）；`QuestionImportPanel` 依新欄位顯示敘述。
- 收到不含 `answerCellDetails` 或 `descriptionColumn` 的摘要（例如舊版資料）時，視為沒有敘述，不報錯。
