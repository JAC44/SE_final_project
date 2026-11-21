# HTTP API Contract: 子功能 1

**Base path**: `/api`（開發時由 Vite proxy 轉送到後端 `http://127.0.0.1:8000`）

## 共通規則

- 請求與回應皆為 JSON（UTF-8）。
- 需要身分的端點以 `Authorization: Bearer <sessionToken>` 帶 token（research R1）。
- 錯誤回應格式（research R8）：

```json
{ "error": { "code": "GROUP_NOT_FOUND", "message": "組別代碼不存在，請確認後重新輸入" } }
```

- `phase` 值：`PREPARING` | `ANSWERING` | `ENDED` | `RESULT_PUBLISHED`。
- `GroupSummary`：`{ "code": "Group1", "memberCount": 2 }`。

## 錯誤代碼

| code | HTTP | message（前端直接顯示） |
|------|------|-------------------------|
| `INVALID_CREDENTIALS` | 401 | 帳號或密碼錯誤 |
| `UNAUTHENTICATED` | 401 | 連線已失效，請重新登入或加入 |
| `FORBIDDEN` | 403 | 只有老師可以執行此操作 |
| `EMPTY_GROUP_CODE` | 422 | 請輸入組別代碼 |
| `GROUP_NOT_FOUND` | 404 | 組別代碼不存在，請確認後重新輸入 |
| `NO_QUESTIONS` | 409 | 尚未匯入題目，無法開啟搶答 |
| `INVALID_TRANSITION` | 409 | 目前階段為「{階段}」，無法執行此操作 |
| `PHASE_LOCKED` | 409 | 只有在「準備中」才能修改組別代碼 |
| `INVALID_GROUP_CODE` | 422 | 組別代碼不可空白，且長度不可超過 32 字 |
| `DUPLICATE_GROUP_CODE` | 409 | 組別代碼已存在 |

---

## POST `/api/auth/teacher/login`

老師登入（FR-002、FR-003、FR-004a）。不需 token。

Request：`{ "account": "T001", "password": "T001" }`

200：

```json
{
  "sessionToken": "<token>",
  "role": "teacher",
  "phase": "PREPARING",
  "groups": [ { "code": "Group1", "memberCount": 0 } ]
}
```

401 `INVALID_CREDENTIALS`（帳號或密碼錯誤、留空）。

## POST `/api/students/join`

學生以組別代碼加入（FR-005～FR-011）。不需 token。任何階段皆可（FR-005）。

Request：`{ "groupCode": " group3 " }`

200：

```json
{ "sessionToken": "<token>", "role": "student", "group": "Group3", "phase": "ANSWERING" }
```

- `group` 為清單中的正式寫法。
- 回應中**不得**包含其他組別或成員數（FR-011、原則 II）。

422 `EMPTY_GROUP_CODE`；404 `GROUP_NOT_FOUND`。

## GET `/api/activity/phase`

取得目前階段（FR-017、FR-020）。需 token（老師或學生）。

200：`{ "phase": "ENDED", "changedAt": "2026-11-21T09:30:00Z" }`

401 `UNAUTHENTICATED`。

## POST `/api/activity/phase/open-answering`

開啟搶答（FR-013～FR-015、FR-018）。需老師 token。

200：`{ "accepted": true, "phase": "ANSWERING" }`，並廣播 `phase_changed`。

- 401 `UNAUTHENTICATED`；403 `FORBIDDEN`（學生 token）。
- 409 `NO_QUESTIONS`：題目數為 0，階段維持 `PREPARING`。
- 409 `INVALID_TRANSITION`：目前不是 `PREPARING`；錯誤回應額外帶 `"phase": "<目前階段>"`。

## POST `/api/activity/phase/end-answering`

結束搶答。需老師 token。

200：`{ "accepted": true, "phase": "ENDED" }`，並廣播 `phase_changed`。

401 / 403 同上；409 `INVALID_TRANSITION`（目前不是 `ANSWERING`）。

> `publish-result` 端點保留給子功能 4，本子功能不提供。

## GET `/api/groups`

組別清單與各組成員數（FR-021）。需老師 token。

200：`{ "groups": [ { "code": "Group1", "memberCount": 2 }, ... ] }`

> **組別修改端點共通規則（POST／PATCH／DELETE）**：API 層只檢查老師身分（401／403），不檢查階段。
> 「是否為準備中」由 `GroupRegistry` 取得 `AppState.activity_lock` 後在鎖內檢查，不通過回 409 `PHASE_LOCKED`。
> 此鎖與階段切換（含開啟搶答）共用，因此組別修改與開啟搶答不會同時進行（research R11）。

## POST `/api/groups`

新增組別（FR-022）。需老師 token。

Request：`{ "code": "TeamA" }` → 201：`{ "groups": [ ...更新後清單 ] }`

409 `PHASE_LOCKED`、`DUPLICATE_GROUP_CODE`；422 `INVALID_GROUP_CODE`。

## PATCH `/api/groups/{code}`

改名（FR-022～FR-024）。需老師 token。`{code}` 不分大小寫比對。組別可有成員。

Request：`{ "newCode": "TeamB" }` → 200：`{ "groups": [ ... ], "kickedMembers": 2 }`

- 該組所有成員身分立即失效；已連線者在回應前收到 WebSocket `kicked`（`reason: "GROUP_RENAMED"`、`newCode`）並以 4410 關閉。
- 被踢回的 token 之後呼叫任何端點皆回 401 `UNAUTHENTICATED`。

404 `GROUP_NOT_FOUND`；409 `PHASE_LOCKED`、`DUPLICATE_GROUP_CODE`；422 `INVALID_GROUP_CODE`。

## DELETE `/api/groups/{code}`

移除組別（FR-022～FR-024）。需老師 token。組別可有成員。

200：`{ "groups": [ ... ], "kickedMembers": 2 }`

- 該組所有成員身分立即失效；已連線者在回應前收到 WebSocket `kicked`（`reason: "GROUP_REMOVED"`）並以 4410 關閉。

404 `GROUP_NOT_FOUND`；409 `PHASE_LOCKED`。

---

## 預留給後續子功能的路由前綴

| 前綴 | 子功能 |
|------|--------|
| `/api/questions` | 2 — Guided Notes 匯入 |
| `/api/submissions` | 3 — 搶答流程 |
| `/api/results`、`/api/activity/phase/publish-result` | 4 — 結果確認 |
| `/api/exports` | 5 — 匯出 |
