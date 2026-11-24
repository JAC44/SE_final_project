# HTTP API Contract: 子功能 3＋4

沿用子功能 1 的約定：`Authorization: Bearer <sessionToken>`（不使用 Cookie）、錯誤格式 `{"error": {"code", "message", ...}}`、JSON camelCase。
既有端點的行為不變；`view` 的結構見 [view-projection.md](./view-projection.md)。

## `GET /api/view`

- 身分：任何有效的老師或學生（否則 401 `UNAUTHENTICATED`）。
- 200：`{ "view": <ViewProjector.project(session)> }`。
- 用途：前端重新連線前後的補救讀取、HTTP 通道的隔離測試。

## `POST /api/answers`

- 身分：學生（老師 403 `STUDENT_ONLY`；無效身分 401 `UNAUTHENTICATED`）。
- 本體：

```json
{ "questionNumber": "1", "answers": ["第 1 格答案", "第 2 格答案"] }
```

  只讀這兩個欄位；其他欄位（例如時間、順位）一律忽略（research R3）。`answers` 依作答格的題內順序。
- 200：`{ "accepted": true, "view": <送出者的新 view> }`（學生投影，不含順位）。
- 檢查順序與錯誤（research R2）：

| 順序 | 情況 | 狀態 | `code` | 訊息 | 額外欄位 |
|------|------|------|--------|------|----------|
| 1 | 階段為準備中 | 409 | `ANSWERING_NOT_OPEN` | 搶答尚未開始，無法送出 | `phase` |
| 1 | 階段為已結束或結果已公布 | 409 | `ANSWERING_CLOSED` | 搶答已結束，無法送出 | `phase` |
| 2 | 題號不存在 | 404 | `QUESTION_NOT_FOUND` | 題號不存在 | |
| 3 | 本組已送出此題 | 409 | `ALREADY_SUBMITTED` | 本組已送出此題，不可修改 | |
| 4 | 作答格數不符 | 422 | `CELL_COUNT_MISMATCH` | 作答格數量不符，請重新整理後再送出 | `expected` |
| 5 | 有空白格 | 422 | `INCOMPLETE_ANSWER` | 第 {格號} 格尚未填寫 | `emptyCells`、`tooLongCells` |
| 5 | 有超過 200 字的格（且無空白格） | 422 | `ANSWER_TOO_LONG` | 第 {格號} 格超過 200 字 | `tooLongCells` |
| — | 本體格式錯誤 | 422 | `VALIDATION_ERROR` | 請求內容格式不正確 | |

  `{格號}` 以「、」串接，例如「第 1、3 格尚未填寫」。被拒絕時伺服器狀態完全不變、不推送。

## `POST /api/results/decisions`

- 身分：老師（學生 403 `FORBIDDEN`）。
- 本體：`{ "questionNumber": "1", "kind": "WINNER", "winnerGroup": "Group1" }` 或 `{ "questionNumber": "1", "kind": "NO_CORRECT" }`。
- 200：`{ "decision": { "questionNumber": "1", "kind": "WINNER", "winnerGroup": "Group1", "isDefault": false }, "changed": true }`；
  與目前判定相同時 `changed: false`，不推送。
- 依伺服器收到順序套用，後到者生效，不比對畫面上的原判定（clarify Q3）。

| 情況 | 狀態 | `code` | 訊息 | 額外欄位 |
|------|------|--------|------|----------|
| 階段不是已結束（含結果已公布） | 409 | `DECISION_LOCKED` | 目前階段為「{階段}」，無法變更判定 | `phase`（目前階段名稱，例如 `RESULT_PUBLISHED`） |
| 題號不存在 | 404 | `QUESTION_NOT_FOUND` | 題號不存在 | |
| `WINNER` 但該組未送出此題（含沒有任何提交的題目） | 422 | `GROUP_NOT_SUBMITTED` | 只能選擇有送出此題答案的組別 | |

## `POST /api/activity/phase/publish-result`

- 身分：老師。
- 200：`{ "accepted": true, "phase": "RESULT_PUBLISHED" }`（沿用 `PhaseChangeResponse`）。
- 非「已結束」：409 `INVALID_TRANSITION`「目前階段為「{階段}」，無法執行此操作」（沿用子功能 1）；兩個分頁同時公布時第二個收到此錯誤。

## 既有端點的變更

| 端點 | 變更 |
|------|------|
| `POST /api/activity/phase/open-answering`、`end-answering` | 回應不變；轉換後推送 `view_updated`；`end-answering` 在同一把鎖內建立預設判定 |
| `POST /api/students/join` | 回應不變；之後 WebSocket `snapshot` 含 `view` |
| 其餘 | 不變 |

## 字數計算（伺服器與前端共用的測試案例）

字數 = 去除前後空白後的擴充字素群數（research R4）。以下案例的預期值在 pytest 與 Vitest 中都必須相同：

| 輸入 | 字數 |
|------|------|
| `中文，答案。` | 6 |
| `ABC def` | 7 |
| `👍`、`👍🏽`、`👨‍👩‍👧‍👦`、`👩🏽‍💻`、`🏴󠁧󠁢󠁥󠁮󠁧󠁿`、`1️⃣`、`❤️`、`é`（e＋U+0301）、`각`（U+1100 U+1161 U+11A8） | 各 1 |
| `🇹🇼🇯🇵` | 2 |
| `🇹`（單一區域指示符） | 1 |
| `a\r\nb` | 3 |
| 200 個 `👨‍👩‍👧‍👦` | 200（可送出） |
| 199 個 `中` ＋ `👍🏽` | 200（可送出） |
| 201 個 `中` | 201（`ANSWER_TOO_LONG`） |
| `"  " + 200 個中 + "　"` | 200（可送出，前後空白不計） |
