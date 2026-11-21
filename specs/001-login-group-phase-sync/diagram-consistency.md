# 圖表與程式碼一致性檢查（constitution 原則 VIII）

**日期**：2026-11-22｜**範圍**：`diagrams/sf1-class.puml`、`diagrams/sf1-sequence.puml`、`diagrams/system-component.puml`
**方法**：逐項比對圖與 `backend/app/`、`frontend/src/`。不一致時，能以小改動貼近藍圖的改程式，其餘更新 `.puml`，
並以 `java -jar plantuml.jar "./diagrams/*.puml"` 重新產生三張 PNG（皆已確認無語法錯誤並檢視輸出）。

## 結果摘要

- 一致：類別圖的類別、屬性、方法大多與程式一致；時序圖六段流程順序一致；元件圖子功能 1 的組件都存在。
- 發現並處理 **15 項差異**：2 項改程式（S1、S2，涉及 4 個檔案）、13 項更新圖表（C1–C6、S3、S4、K1–K5）。K6 為檢查通過項目。

## 類別圖（`sf1-class.puml`）

| # | 差異 | 處理 | 位置 |
|---|------|------|------|
| C1 | `AppState` 有 `teacher_auth`（`TeacherAuthService`），圖上沒有 | 更新圖：新增 `+teacherAuth`、`AppState *-- TeacherAuthService` | `state.py` |
| C2 | `PhaseBroadcaster` 建構時持有 `AppState`，經由它取得 `SessionRegistry`／`GroupRegistry`，圖上只畫直接相依 | 更新圖：新增 `PhaseBroadcaster --> AppState`，並在 `AppState` 註解說明各服務經由它取得協作者（原有邏輯相依保留） | `broadcaster.py` |
| C3 | `TeacherAuthService` 同樣持有 `AppState` | 更新圖：新增 `TeacherAuthService --> AppState` | `teacher_auth.py` |
| C4 | `SessionRegistry` 有 `create_teacher()`、`create_student()`、`new_session_id()`、可注入的 `clock`，圖上沒有 | 更新圖：補上四個成員；`TeacherAuthService`、`GroupRegistry` 的關聯標示改為 `createTeacher()`／`createStudent()` | `session_registry.py` |
| C5 | `Activity.transition_to` 回傳 `PhaseChangeNotice`，圖上為 `void` | 更新圖：回傳型別改為 `PhaseChangeNotice` | `activity.py` |
| C6 | `PhaseTransition.guards` 實作為 guard 名稱字串（如 `has_questions`），圖上為 `List<Guard>` | 更新圖：改為 `List<String>` 並註明例子 | `phase.py` |

類別圖其餘項目逐一核對一致：`ActivityPhase`（四個值與 `canTransitionTo`）、`PhaseChangeResult`、`PhaseChangeNotice`、
`PhaseBroadcaster`（`broadcast`／`broadcastGroupCounts`／`notifyKicked`）、`KickNotice`／`KickReason`、`TeacherAccount`、
`ClientSession` 及子類別、`SessionRegistry` 其餘方法（含 `removeGroupMembers`）、`Group`、`GroupSummary`、
`GroupRegistry`（`join`／`find`／`listWithMemberCounts`／`addGroup`／`removeGroup`／`renameGroup`）、`AppState.activityLock`、
`GroupRegistry → AppState`、`GroupRegistry ..> ActivityPhaseManager : currentPhase()`。

## 時序圖（`sf1-sequence.puml`）

| # | 差異 | 處理 | 位置 |
|---|------|------|------|
| S1 | 第 1、2、5 段圖上由 API 呼叫 `Phase.currentPhase()`，程式的登入、加入與 WebSocket 快照直接讀 `state.activity.phase` | **改程式**：三處改為 `state.phase_manager.current_phase()` | `routers/auth.py`、`routers/students.py`、`api/ws.py` |
| S2 | 第 3、4、6 段圖上 API 呼叫 `SessionRegistry.isTeacher()`，程式的 `require_teacher` 用 `isinstance` 判斷 | **改程式**：`require_teacher` 改為呼叫 `session_registry.is_teacher()`，仍是老師身分的唯一檢查點 | `deps.py` |
| S3 | 第 1、2 段圖上 `register(TeacherSession／StudentMember)`，程式由 `create_teacher()`／`create_student()` 建立並登記 | 更新圖：訊息改為 `createTeacher()`、`createStudent(group)` | `session_registry.py` |
| S4 | 第 6 段「移除／改名」圖上以 `par` 表示踢回與 `broadcastGroupCounts()` 並行，程式是先 `notify_kicked` 完成再 `broadcast_group_counts()`（循序） | 更新圖：改為循序；另補上「更新組別清單」一步與「先完成清單更新與成員移除，才送出第一則通知」註解 | `group_registry.py` |

時序圖其餘部分核對一致：第 3 段「取得 `activityLock` → 檢查階段 → 檢查題目數 → 轉換 → 廣播 → 釋放」、
第 4 段、第 5 段（4401、離開後 `remove` 並 `broadcastGroupCounts`）、第 6 段「`GroupRegistry` 取得 `activityLock` →
`currentPhase()` 檢查 → `PHASE_LOCKED` 或踢回」，且 `routers/groups.py` 只用 `require_teacher`、不檢查階段
（`tests/api/test_groups.py::test_router_does_not_check_phase` 驗證）。

## 元件圖（`system-component.puml`）

| # | 差異 | 處理 | 位置 |
|---|------|------|------|
| K1 | 圖上老師控制台、學生活動畫面直接訂閱「階段同步用戶端」；程式由 `SessionProvider` 持有唯一的 `PhaseSyncClient`，畫面經 `useSession()` 讀取 | 更新圖：新增 `SessionProvider` 組件；登入／加入畫面 → `SessionProvider`、`SessionProvider → 階段同步用戶端`（全頁唯一一個）、畫面 → `SessionProvider` | `SessionProvider.tsx` |
| K2 | `GroupRegistry` 在鎖內呼叫 `phase_manager.current_phase()`，元件圖缺這條相依 | 更新圖：新增 `Groups ..> Phase` | `group_registry.py` |
| K3 | `PhaseBroadcaster` 為老師推送人數時呼叫 `GroupRegistry.list_with_member_counts()`，圖上沒有 | 更新圖：新增 `Broadcaster ..> Groups` | `broadcaster.py` |
| K4 | 即時通知通道的快照取用 `GroupRegistry`（老師組別人數）與 `ActivityPhaseManager`（階段），圖上只有 `RtChannel → Sessions` | 更新圖：新增 `RtChannel → Groups`、`RtChannel → Phase` | `api/ws.py` |
| K5 | `Phase ..> QBank` 在子功能 1 實際依賴 `QuestionCountProvider` 替身 | 更新圖：標籤註明「子功能 2 完成前由 QuestionCountProvider 替身提供」 | `question_count.py` |
| K6 | 前端「階段同步用戶端為單一模組」 | 一致：全專案只有 `SessionProvider.tsx` 一處 `new PhaseSyncClient`（`grep` 確認） | — |

元件圖其餘子功能 1 組件（`TeacherAuthService`、`SessionRegistry`、`GroupRegistry`、`ActivityPhaseManager`、
`PhaseBroadcaster`、HTTP API、即時通知通道、活動狀態儲存）都存在，相依方向一致，包含 `Phase ..> QuestionCountProvider`。

## 與 `quickstart.md` §6 清單對照

- [x] `sf1-class.puml` 每個類別都有對應程式，方法名稱一致（snake_case 對應）。
- [x] `ActivityPhase` 四個值與轉換規則與類別圖註解一致（`tests/unit/test_phase.py`）。
- [x] `sf1-sequence.puml` 六段流程順序與實作一致（S1–S4 處理後）。
- [x] `system-component.puml` 子功能 1 組件都存在、相依方向一致（K1–K5 處理後）。
- [x] 前端階段同步用戶端為單一模組。

## 重新產生 PNG

```powershell
java -jar plantuml.jar "./diagrams/*.puml"
```

三張 PNG 已更新（`sf1-class.png`、`sf1-sequence.png`、`system-component.png`）。
