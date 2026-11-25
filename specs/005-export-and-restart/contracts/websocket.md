# WebSocket Contract: 子功能 5

沿用 `/ws` 通道與子功能 3＋4 的 `snapshot.view`、`view_updated`（內容一律由 `ViewProjector.project(session)` 產生）。本功能不新增訊息種類。

## 老師 view 的 `export` 區塊（新增，只在 RESULT_PUBLISHED，且有紀錄時才出現）

- **出現條件**：階段為 RESULT_PUBLISHED，**且**符合下列任一——本場已匯出過 CSV（`csvExportedAt` 不為 `null`）、已有寫回結果（`last` 不為 `null`）、寫回進行中（`inProgress` 為 `true`）。三者皆無時**整個 `export` 鍵省略**（實作：`ViewProjector._export_block()` 回傳 `None`）。
- **缺少即預設值**：前端收到沒有 `export` 的 view，一律視為 `csvExportedAt = null`、`writeback = { inProgress: false, last: null }`，不得因缺少而報錯。
- 其他階段（PREPARING、ANSWERING、ENDED）的老師 view 沒有 `export`。

```json
{
  "role": "teacher", "phase": "RESULT_PUBLISHED", "groups": ["…"], "board": ["…"], "results": ["…"],
  "export": {
    "csvExportedAt": "2026-11-25T06:30:05Z",
    "writeback": { "inProgress": false, "last": { "status": "SUCCEEDED", "finishedAt": "…", "questionCount": 3, "cellCount": 4, "...": "WritebackResult" } }
  }
}
```

學生 view 在任何階段都**不含** `export` 區塊（測試以鍵名掃描）。

## 推送時機

| 事件 | 推送 | 對象 |
|------|------|------|
| 匯出 CSV 成功 | `view_updated`（`export.csvExportedAt`） | 全部老師 |
| 寫回開始 | `view_updated`（`export.writeback.inProgress = true`） | 全部老師 |
| 寫回結束（成功、失敗、中斷） | `view_updated`（`inProgress = false`、`last`） | 全部老師（FR-019，2 秒內） |
| 重新開始 | 依序：`phase_changed`（`PREPARING`）→ `questions_updated`（`summary: null`）→ `view_updated` | `phase_changed`、`view_updated` 送全部；`questions_updated` 只送老師 |

## 重新開始後學生收到的內容

```json
{ "type": "phase_changed", "phase": "PREPARING", "changedAt": "…" }
{ "type": "view_updated", "view": { "role": "student", "phase": "PREPARING", "group": "Group1" } }
```

- 學生**不會**收到 `kicked`，連線不被關閉，token 持續有效；之後的 `snapshot`、`GET /api/view` 照常。
- 學生 view 為準備中結構（子功能 3＋4 view-projection），不含題目、答案、順位或結果。

## `questions_updated` 的修訂（由 005 修訂子功能 2 契約）

- 重新開始時送 `{ "type": "questions_updated", "summary": null }`（只送老師），老師的匯入畫面清空題號清單。
- 前端：`summary` 為 `null` 時清空 `questions` 狀態（`SessionProvider.setQuestions(null)`）。
