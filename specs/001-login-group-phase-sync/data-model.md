# Data Model: 子功能 1 — 登入、組別加入與活動階段同步

**Date**: 2026-11-21 | **Blueprint**: [`diagrams/sf1-class.puml`](../../diagrams/sf1-class.puml)

所有資料只存在後端記憶體中（`AppState`，組件圖的「活動狀態儲存」），系統重啟即回到初始狀態。
類別名稱與類別圖一致；下列欄位型別以 Python 表示。

## ActivityPhase（enum）

| 值 | 顯示名稱 |
|----|----------|
| `PREPARING` | 準備中（初始） |
| `ANSWERING` | 搶答中 |
| `ENDED` | 已結束 |
| `RESULT_PUBLISHED` | 結果已公布（終止，無出邊）。**[由 005 修訂](../005-export-and-restart/data-model.md)（D2）**：可重新開始回到準備中，不再是終止階段 |

### 轉換表（PhaseTransition）

| 動作 | 起始 | 目標 | Guard | 提供者 |
|------|------|------|-------|--------|
| `open_answering` | `PREPARING` | `ANSWERING` | 題目數 > 0（`QuestionCountProvider`） | 子功能 1 |
| `end_answering` | `ANSWERING` | `ENDED` | 無 | 子功能 1 |
| `publish_result` | `ENDED` | `RESULT_PUBLISHED` | 由子功能 4 補充 | 轉換由子功能 1 定義，端點由子功能 4 提供 |

- `ActivityPhase.can_transition_to(next)`：查轉換表。
- 新增 guard 只需在轉換表登記，不修改 `ActivityPhaseManager`（research R5）。

## Activity

| 欄位 | 型別 | 說明 |
|------|------|------|
| `phase` | `ActivityPhase` | 初始 `PREPARING` |
| `phase_changed_at` | `datetime` | 最近一次轉換時間（伺服器時間，原則 III） |

- 系統同時只有一個 `Activity`（FR-013、spec Clarifications）。

## PhaseChangeResult

| 欄位 | 型別 | 說明 |
|------|------|------|
| `accepted` | `bool` | 是否轉換成功 |
| `phase` | `ActivityPhase` | 處理後的目前階段 |
| `reason` | `str \| None` | 被拒絕時的錯誤代碼（如 `NO_QUESTIONS`、`INVALID_TRANSITION`） |

## PhaseChangeNotice

| 欄位 | 型別 | 說明 |
|------|------|------|
| `phase` | `ActivityPhase` | 新階段 |
| `changed_at` | `datetime` | 伺服器轉換時間 |

對應 WebSocket 訊息 `phase_changed`（[contracts/websocket.md](./contracts/websocket.md)）。

## TeacherAccount

| 欄位 | 型別 | 說明 |
|------|------|------|
| `account` | `str` | `"T001"`（僅供本機示範） |
| `password` | `str` | `"T001"`（僅供本機示範；不出現在任何回應中） |

- `verify(account, password)`：兩欄皆以 `secrets.compare_digest` 比對；任一不符或空白即失敗（FR-003）。

## ClientSession（抽象）→ TeacherSession / StudentMember

| 欄位 | 型別 | 說明 |
|------|------|------|
| `session_id` | `str` | 隨機 token，同時作為認證憑證（research R1） |
| `role` | `"teacher" \| "student"` | 由子類別決定 |
| `connected_at` | `datetime` | 登入或加入時間 |
| `status` | `PENDING \| CONNECTED \| DISCONNECTED` | WebSocket 連線狀態 |
| `status_changed_at` | `datetime` | 用於 10 秒逾時判定 |
| `websocket` | 連線物件或 `None` | 僅在 `CONNECTED` 時存在 |

`StudentMember` 另有：

| 欄位 | 型別 | 說明 |
|------|------|------|
| `group_code` | `str` | 所屬組別的正式寫法 |
| `joined_at` | `datetime` | 加入時間 |

### 連線狀態轉換（research R3）

```text
登入/加入成功 ─► PENDING ──WS 認證成功──► CONNECTED
PENDING ──10 秒未連上──► 移除
CONNECTED ──正常關閉 1000/1001──► 移除
CONNECTED ──異常中斷──► DISCONNECTED ──10 秒內重連──► CONNECTED
DISCONNECTED ──逾時──► 移除
任何狀態的學生成員 ──所屬組別被移除或改名──► 立即移除（CONNECTED 者先收到 kicked，再以 4410 關閉）
```

成員被移除後，老師端收到 `groups_updated`。被踢回的 token 不能再恢復（research R11）。

## SessionRegistry

- 以 `session_id` 為鍵保存所有 `ClientSession`。
- 方法：`register`、`remove`、`get`、`is_teacher`、`all_sessions`、`connected_sessions`、`teacher_sessions`、`member_count(group_code)`、
  `attach_websocket`、`mark_disconnected`、`sweep_expired`（清除逾時連線）、
  `remove_group_members(code)`（移除並回傳該組所有成員，供踢回通知）。

## Group

| 欄位 | 型別 | 說明 |
|------|------|------|
| `code` | `str` | 正式寫法，例如 `Group1` |

- `matches(input)`：`input.strip().casefold() == code.casefold()`（FR-007）。
- 成員數不存在 `Group` 上，由 `SessionRegistry.member_count(group_code)` 即時計算，避免兩份資料不一致。
- **人數計算規則**（FR-021）：狀態為 `PENDING`、`CONNECTED`、`DISCONNECTED` 的學生成員都計入該組人數；
  成員從 `SessionRegistry` 移除（正常關閉、逾時、被踢回）後才扣除。

## GroupSummary（domain）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `code` | `str` | 組別正式寫法 |
| `member_count` | `int` | 依上述人數計算規則取得 |

- 定義在 `backend/app/domain/group.py`，由 `GroupRegistry.list_with_member_counts()` 回傳。
- API 層（`backend/app/api/schemas.py`）另有同名回應模型，負責轉成 camelCase 的 `{ "code", "memberCount" }`；
  service 與 domain 不依賴 API 層型別。

## GroupRegistry

- 初始清單：`Group1`…`Group10`，保持新增順序。
- 驗證規則：

| 操作 | 規則 | 失敗代碼 |
|------|------|----------|
| `join(code)` | 去除空白後不可為空 | `EMPTY_GROUP_CODE` |
| `join(code)` | 必須比對到清單中的組別 | `GROUP_NOT_FOUND` |
| `add/remove/rename` | 僅限 `PREPARING`（由 `GroupRegistry` 在共用鎖內檢查） | `PHASE_LOCKED` |
| `add/rename` | 新代碼去除空白後非空，長度 ≤ 32 | `INVALID_GROUP_CODE` |
| `add/rename` | 不得與既有代碼重複（不分大小寫；改名為自己的大小寫變體除外） | `DUPLICATE_GROUP_CODE` |
| `remove/rename` | 組別必須存在 | `GROUP_NOT_FOUND` |

- 每組成員數無上限（FR-008）。
- `remove/rename` **不**檢查成員數（FR-024）：成功後回傳被踢回的成員清單，該組成員身分立即失效，
  已連線者收到 `KickNotice`（見下）。改名為大小寫變體（如 `Group1` → `GROUP1`）同樣視為改名並踢回成員。
- 清單變更後，老師端收到 `groups_updated`。
- `add/remove/rename` 全程在 `AppState.activity_lock` 內執行（見 AppState），階段檢查由 `GroupRegistry` 負責，
  API 層不另外檢查階段。

## KickNotice／KickReason

| 欄位 | 型別 | 說明 |
|------|------|------|
| `reason` | `KickReason` | `GROUP_REMOVED` 或 `GROUP_RENAMED` |
| `new_code` | `str \| None` | 僅 `GROUP_RENAMED` 時提供新代碼 |
| `message` | `str` | `GROUP_REMOVED`：「該組別已被移除」；`GROUP_RENAMED`：「組別代碼已變更為 {new_code}，請以新代碼重新加入」 |

對應 WebSocket 訊息 `kicked`（[contracts/websocket.md](./contracts/websocket.md)），只送給被踢回的成員。

## QuestionCountProvider（介面，子功能 2 提供）

- `get_question_count() -> int`
- 子功能 1 實作：`ZeroQuestionCountProvider`（回傳 0）；`FixedQuestionCountProvider(n)`（僅在設定
  `VIBE_DEV_QUESTION_COUNT` 時使用，供人工驗證，子功能 2 完成後移除）。

## AppState（活動狀態儲存）

單一容器，持有 `Activity`、`SessionRegistry`、`GroupRegistry`，以及一把共用的 `activity_lock`（`asyncio.Lock`）。
`ActivityPhaseManager` 的所有階段切換（含開啟搶答）與 `GroupRegistry` 的新增、移除、改名都必須取得這把鎖，
因此改名或移除進行中不會同時開啟搶答，反之亦然。
以 FastAPI 依賴注入提供給各 router，測試時每個測試建立全新的 `AppState`。
後續子功能在此加入 `QuestionBank`、`Submissions` 等欄位。
