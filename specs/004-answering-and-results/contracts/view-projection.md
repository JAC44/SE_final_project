# View Projection Contract: 子功能 3＋4

給前端的題目、提交、判定、結果資料**只能**由 `ViewProjector.project(session)` 產生（research R6）。
它是 `GET /api/view`、`POST /api/answers` 成功回應、WebSocket `snapshot.view` 與 `view_updated.view` 的唯一來源。
JSON 欄位一律 camelCase；以下 `…` 表示同結構重複。

## 共用結構

```jsonc
// QuestionView：題目（學生與老師共用；不含工作表、儲存格位置或試算表 ID）
{ "number": "1", "cellCount": 2,
  "cells": [ { "index": 1, "description": "…", "descriptionTruncated": false },
             { "index": 2, "description": "",  "descriptionTruncated": false } ] }

// SubmissionView：某組的提交（只在允許的角色與階段出現）
{ "group": "Group2", "rank": 1, "answers": ["…", "…"] }
```

## 學生（role = "student"）

| 階段 | `view` 內容 |
|------|-------------|
| 準備中 | `{ "role": "student", "phase": "PREPARING", "group": "Group1" }` |
| 搶答中 | 見下方 A |
| 已結束 | `{ "role": "student", "phase": "ENDED", "group": "Group1", "awaitingConfirmation": true }` |
| 結果已公布 | 見下方 B |

**A. 搶答中**

```json
{
  "role": "student", "phase": "ANSWERING", "group": "Group1",
  "questions": [ { "number": "1", "cellCount": 2, "cells": [ … ] }, … ],
  "ownSubmissions": [ { "questionNumber": "1", "answers": ["答案一", "答案二"] } ]
}
```

- `ownSubmissions` 只含**本組**已送出的題目；沒有 `rank`、`receivedSeq`、`submittedBy`、送出時間。
- 未出現在 `ownSubmissions` 的題目即「未送出」。

**B. 結果已公布**

```json
{
  "role": "student", "phase": "RESULT_PUBLISHED", "group": "Group1",
  "results": [
    { "question": { "number": "1", "cellCount": 2, "cells": [ … ] },
      "decision": { "kind": "WINNER", "winnerGroup": "Group1" },
      "submissions": [ { "group": "Group2", "rank": 1, "answers": [ … ] },
                       { "group": "Group1", "rank": 2, "answers": [ … ] } ] },
    { "question": { … }, "decision": { "kind": "NO_CORRECT", "winnerGroup": null }, "submissions": [] }
  ]
}
```

### 學生投影永遠不含（測試以 JSON 鍵名與標記字串檢查）

| 階段 | 不得出現 |
|------|----------|
| 準備中 | `questions`、`results`、`ownSubmissions`、任何題號、作答格數、敘述 |
| 搶答中 | 他組的任何資訊（組別代碼除本組外不得出現）、`rank`、`receivedSeq`、`submittedBy`、`decision`、`results`、`cell`、`sheetName`、`spreadsheetId` |
| 已結束 | `questions`、`ownSubmissions`、`results`、`answers`、`rank`、`decision`（含本組答案，clarify Q2） |
| 結果已公布 | `receivedSeq`、`submittedBy`、`cell`、`sheetName`、`spreadsheetId` |

## 老師（role = "teacher"）

| 階段 | `view` 內容 |
|------|-------------|
| 準備中 | `{ "role": "teacher", "phase": "PREPARING" }`（題庫摘要沿用子功能 2 的 `questions_updated` 與 `import-status`） |
| 搶答中 | `{ "role": "teacher", "phase": "ANSWERING", "groups": [...], "board": [...] }` |
| 已結束 | 同上，另加 `"decisions": [...]` |
| 結果已公布 | `{ "role": "teacher", "phase": "RESULT_PUBLISHED", "groups": [...], "board": [...], "results": [...] }`；欄位恰為 `role`、`phase`、`groups`、`board`、`results`（[由 005 修訂](../../005-export-and-restart/contracts/websocket.md)：有匯出或寫回紀錄、或寫回進行中時另有 `export`，缺少視為預設值；學生永遠沒有），**不含 `decisions`**（判定已在 `results` 的 `decision` 內）；`results` 與學生相同結構 |

```json
{
  "role": "teacher", "phase": "ENDED",
  "groups": ["Group1", "Group2", "Group3"],
  "board": [
    { "question": { "number": "1", "cellCount": 2, "cells": [ … ] },
      "submissions": [ { "group": "Group2", "rank": 1, "answers": [ … ] },
                       { "group": "Group1", "rank": 2, "answers": [ … ] } ] }
  ],
  "decisions": [ { "questionNumber": "1", "kind": "WINNER", "winnerGroup": "Group2", "isDefault": true } ]
}
```

- `groups`：目前所有組別代碼（含成員數 0 的組），畫面據此列出「未送出」。
- `board[].submissions` 依 `rank` 排列；不在其中的組別即未送出。
- 老師投影同樣不含 `submittedBy`。

## 推送對象（research R7）

| 事件 | 收到 `view_updated` 的連線 |
|------|---------------------------|
| 階段變更 | 全部（在 `phase_changed` 之後） |
| 送出被接受 | 送出組的成員 ＋ 全部老師 |
| 判定變更 | 全部老師 |
| 送出被拒絕、判定未變更 | 無 |
