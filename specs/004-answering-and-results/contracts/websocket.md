# WebSocket Contract: 子功能 3＋4

沿用 `/ws` 通道（子功能 1 `contracts/websocket.md`）：連線後送 `{"type":"auth","token":…}`，伺服器只推送、不接受操作；
`ping`／`pong`、`phase_changed`、`groups_updated`、`questions_updated`、`kicked`、關閉代碼 4401／4409／4410 皆不變。

## `snapshot`（修改：新增 `view`）

認證成功（含重新連線）後的第一則訊息：

```json
{ "type": "snapshot", "role": "student", "phase": "ANSWERING", "group": "Group1",
  "view": { "...": "ViewProjector.project(session)，見 view-projection.md" } }
```

老師的 `snapshot` 保留既有的 `groups`（成員數），並新增 `view`。

- 搶答中才加入或重新加入的學生，第一則 `snapshot` 即含題目與本組送出狀態（FR-002）。
- 斷線後重連：前端重新 `auth`，伺服器回新的 `snapshot`；`view` 與 `GET /api/view` 相同（同一個投影函式）。

## `view_updated`（新增）

```json
{ "type": "view_updated", "view": { "...": "ViewProjector.project(session)" } }
```

- 每則都是完整 view，前端直接取代（research R10）。
- 推送對象只限受影響的連線（research R7）：

| 事件 | 對象 | 順序 |
|------|------|------|
| 開啟搶答、結束搶答、公布結果 | 全部已連線者 | `phase_changed` 之後 |
| 送出被接受 | 送出組的成員 ＋ 全部老師 | 送出的 HTTP 回應之前（在鎖內推送） |
| 判定變更 | 全部老師 | 判定的 HTTP 回應之前 |

- **他組送出時，本組學生不會收到任何訊息**（避免以通知時間推測他組作答狀況，SC-005）。
- 推送在 `activity_lock` 內依序完成，因此老師分頁收到的作答狀況順序與順位一致。

## 前端處理

- `PhaseSyncClient`：`snapshot` → `SessionProvider.setView(msg.view)`；`view_updated` → `setView(msg.view)`。
- 收到沒有 `view` 的 `snapshot`（舊伺服器）時，`view` 視為 `null`，畫面只顯示階段（與子功能 1 相同）。
