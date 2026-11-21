# WebSocket Contract: 子功能 1（即時通知通道）

**Endpoint**: `/ws`（開發時由 Vite proxy 轉送到後端）

通道只負責**伺服器 → 用戶端推送**；所有改變狀態的操作走 [HTTP API](./http-api.md)（research R2）。
所有訊息為 JSON：`{ "type": "<類型>", ...欄位 }`。

## 1. 認證（用戶端 → 伺服器，必須是第一則訊息）

```json
{ "type": "auth", "token": "<sessionToken>" }
```

- 連線後 **5 秒內**未收到有效 `auth` → 伺服器以 `4401` 關閉。
- token 不存在或已逾時 → 以 `4401` 關閉（前端回到登入／加入畫面）。
- 成功 → 伺服器立刻回送 `snapshot`。
- 同一 token 在 `DISCONNECTED` 寬限期內重新認證 → 視為重連，回到 `CONNECTED`（research R3）。
- 同一 token 已有一條 `CONNECTED` 連線時又來一條 → 舊連線以 `4409` 關閉，新連線生效。

## 2. 伺服器 → 用戶端

### `snapshot`（認證成功後立刻送出，FR-017、FR-020）

老師：

```json
{ "type": "snapshot", "role": "teacher", "phase": "PREPARING",
  "groups": [ { "code": "Group1", "memberCount": 0 } ] }
```

學生（不含任何其他組別資訊，FR-011）：

```json
{ "type": "snapshot", "role": "student", "phase": "PREPARING", "group": "Group3" }
```

### `phase_changed`（送給所有 CONNECTED 連線，FR-016）

```json
{ "type": "phase_changed", "phase": "ANSWERING", "changedAt": "2026-11-21T09:30:00Z" }
```

### `groups_updated`（**只送給老師**，FR-021）

在成員加入、離開、逾時移除，或組別清單變更時送出。

```json
{ "type": "groups_updated", "groups": [ { "code": "Group1", "memberCount": 2 } ] }
```

### `kicked`（**只送給被踢回的該組成員**，FR-024、research R11）

老師移除或改名學生所屬組別時送出，之後伺服器立刻以 `4410` 關閉該連線。其他組別不會收到。

```json
{ "type": "kicked", "reason": "GROUP_REMOVED", "message": "該組別已被移除" }
```

```json
{ "type": "kicked", "reason": "GROUP_RENAMED", "newCode": "TeamC",
  "message": "組別代碼已變更為 TeamC，請以新代碼重新加入" }
```

**前端處理**：`PhaseSyncClient` 收到後停止重連，交由 `SessionProvider` 清除記憶體中的 token 與身分，
導回 `/` 加入畫面並顯示 `message`。加入畫面的輸入框保持空白，由學生自行輸入新代碼。

## 3. 用戶端 → 伺服器（認證後）

| type | 用途 |
|------|------|
| `ping` | 保持連線；伺服器回 `{ "type": "pong" }` |

其他訊息一律忽略。

## 4. 關閉碼

| 代碼 | 意義 | 前端處理 |
|------|------|----------|
| 1000 / 1001 | 正常關閉（分頁關閉、重新整理） | 伺服器立即移除連線 |
| 4401 | 未認證、token 無效或已逾時 | 清除記憶體身分，回到登入／加入畫面 |
| 4409 | 同一 token 被新連線取代 | 顯示「此分頁連線已被取代」，不自動重連 |
| 4410 | 所屬組別被移除或改名，身分已失效 | 清除身分，回到加入畫面並顯示 `kicked.message`；若未收到 `kicked`，顯示「所屬組別已變更，請重新加入」；不自動重連 |
| 其他（1006 等） | 異常中斷 | 以 1、2、4 秒間隔重試，10 秒寬限期內恢復；逾時則回到登入／加入畫面 |

## 5. 時序保證

- 同一連線收到的訊息順序與伺服器送出順序一致。
- HTTP 階段切換回應 200 之前，`phase_changed` 已交給所有連線送出（廣播在鎖內完成，research R4）。
- 組別移除／改名的 HTTP 回應 200 之前，`kicked` 已交給該組所有已連線成員送出（research R11）。
