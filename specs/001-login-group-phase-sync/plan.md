# Implementation Plan: 子功能 1 — 登入、組別加入與活動階段同步

**Branch**: `001-login-group-phase-sync` | **Date**: 2026-11-21 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-login-group-phase-sync/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

建立系統的身分與同步基礎：老師以示範帳密登入、學生以組別代碼加入（不使用 Cookie 或瀏覽器儲存，每個分頁都是新身分）、
老師在「準備中」管理組別代碼，並以「開啟搶答」與「結束搶答」切換活動階段，所有分頁在 2 秒內同步。

技術做法：React（Vite + TypeScript）前端與 Python FastAPI 後端，狀態全部存在後端記憶體。
會改變狀態的操作走 HTTP API；階段與組別人數的變化由 WebSocket 推送。分頁身分是記憶體中的 session token。
階段以轉換表加 guard 的狀態機實作，方便後續子功能擴充。
架構依 `diagrams/` 的組件圖、類別圖、時序圖規劃（constitution 原則 VIII）。

## Technical Context

**Language/Version**: Python 3.12+（開發機 3.14.7）；TypeScript 5，Node.js 20+（開發機 24.22.0）

**Primary Dependencies**: 後端 FastAPI、Uvicorn（standard extras，含 WebSocket 支援）、Pydantic v2；
前端 React、React Router、Vite

**Storage**: 後端程序記憶體（`AppState`），不使用資料庫；重啟即清空（spec Clarifications）

**Testing**: 後端 pytest（含 FastAPI `TestClient` 的 HTTP 與 WebSocket 測試）；前端 Vitest + Testing Library + jsdom；
跨分頁人工驗證見 [quickstart.md](./quickstart.md)

**Target Platform**: 本機（Windows 開發機）；後端 `127.0.0.1:8000`，前端 Vite dev server `localhost:5173`

**Project Type**: Web application（frontend + backend）

**Performance Goals**: 階段切換後 2 秒內送達所有分頁（SC-003，以 1 老師 + 30 學生測試；目標規模約 50 個連線）

**Constraints**: 不使用 Cookie、`localStorage`、`sessionStorage`（FR-004）；單一 Uvicorn worker（research R4）；
學生端 API 與推送不得含其他組別資訊（原則 II）；不得寫死示範帳密以外的機敏資料（原則 VI）

**Scale/Scope**: 1 場活動、預設 10 組、約 50 個同時連線、2 個角色入口、4 個畫面（老師登入、老師控制台、學生加入、學生活動畫面）

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 原則 | 檢核 | 結果 |
|------|------|------|
| I. 核心功能完整性 | 本子功能涵蓋老師（登入、開啟／結束搶答、檢視組別）與學生（加入、看階段）；其餘功能由子功能 2–5 補齊，且已預留結構 | ✅ |
| II. 公平性與資訊隔離 | 學生 API 與 WebSocket 推送只含自己組別與階段；`groups_updated` 只送老師；`kicked` 只送被移除／改名組別的成員；階段由伺服器統一推送 | ✅ |
| III. 伺服器為時間權威 | `changedAt`、`joined_at` 皆取伺服器時間；本子功能不採用任何用戶端時間 | ✅ |
| IV. 動態匯入匯出 | 不適用（子功能 2、5）；`QuestionCountProvider` 介面不假設任何儲存格位置 | ✅ N/A |
| V. CSV 匯出 | 不適用（子功能 5）；已預留 `/api/exports` | ✅ N/A |
| VI. 機敏資料保護 | 只有示範帳密 T001/T001，程式註解、README、quickstart 均註明「僅供本機示範」；token 為執行期隨機值，不寫入 repo | ✅ |
| VII. 技術棧 | React + FastAPI；Java 僅用於 PlantUML | ✅ |
| VIII. PlantUML 設計優先 | 以 `system-component`、`sf1-class`、`sf1-sequence` 為藍圖；Phase 1 補充類別圖細節並重新產生 PNG；quickstart §6 列出實作後的一致性檢查 | ✅ |
| IX. 本機模擬 | 前後端皆本機啟動，以多分頁模擬 | ✅ |
| X. 人工與自動驗證 | pytest + Vitest，加上 quickstart §4 的人工驗證步驟 | ✅ |
| XI. 子功能拆分 | 本子功能擁有自己的 spec／plan／tasks；相依記載於 spec | ✅ |

**Phase 0 前**：全部通過，沒有需要說明的違反項目。

**Phase 1 後重新檢核**：全部通過。設計中只有兩個新增項目需要留意：
- `VIBE_DEV_QUESTION_COUNT`：僅供人工驗證的示範設定，不是機敏資料；子功能 2 完成後移除。
- WebSocket 只推送、不接受操作：符合組件圖「HTTP API ＋ 即時通知通道」的分工。
- 組別規則變更後（FR-024）重新檢核：踢回通知只送給該組成員，被踢回的 token 立即失效，仍符合原則 II。

## Design Blueprint（依 diagrams/）

| 圖中元素 | 實作位置 |
|----------|----------|
| 老師前端：登入畫面、老師控制台 | `frontend/src/features/teacher-auth/`、`frontend/src/features/teacher-console/` |
| 學生前端：組別加入畫面、學生活動畫面 | `frontend/src/features/student-join/`、`frontend/src/features/student-activity/` |
| 階段同步用戶端 | `frontend/src/sync/PhaseSyncClient.ts` |
| HTTP API | `backend/app/api/routers/`（`auth.py`、`students.py`、`activity.py`、`groups.py`） |
| 即時通知通道 | `backend/app/api/ws.py` |
| TeacherAuthService、TeacherAccount | `backend/app/services/teacher_auth.py` |
| SessionRegistry、ClientSession／TeacherSession／StudentMember | `backend/app/services/session_registry.py`、`backend/app/domain/session.py` |
| GroupRegistry、Group | `backend/app/services/group_registry.py`、`backend/app/domain/group.py` |
| ActivityPhaseManager、Activity、ActivityPhase、PhaseChangeResult | `backend/app/services/phase_manager.py`、`backend/app/domain/activity.py`、`backend/app/domain/phase.py` |
| PhaseBroadcaster、PhaseChangeNotice、KickNotice、KickReason | `backend/app/services/broadcaster.py`、`backend/app/domain/session.py`（KickNotice） |
| QuestionCountProvider（子功能 2） | `backend/app/services/question_count.py`（介面與子功能 1 的替身實作） |
| 活動狀態儲存（執行期記憶體） | `backend/app/state.py`（`AppState`，持有階段切換與組別管理共用的 `activity_lock`） |

### 圖表調整（Phase 1）

規劃時發現類別圖缺少下列實作需要的細節，已更新 `diagrams/sf1-class.puml` 並重新產生 PNG：
- `ClientSession` 加上 `role`、`status`（PENDING／CONNECTED／DISCONNECTED），並註明 `sessionId` 即 token。
- `SessionRegistry` 加上 `get`、`attachWebSocket`、`markDisconnected`、`sweepExpired`。
- `PhaseBroadcaster` 加上 `broadcastGroupCounts()`（時序圖中「更新各組成員數」只送給老師）。
- `ActivityPhase` 改用轉換表 `PhaseTransition`，包含動作、起訖階段與 guard。
- `ActivityPhaseManager` 註明以鎖保證同時操作只轉換一次。
- 階段註解補上「結果已公布為終止階段」（spec Clarifications）。

組件圖與時序圖在第一輪規劃時不需調整。

### 圖表調整（組別規則變更，FR-024）

- `sf1-sequence.puml`：新增第 6 段「老師移除或改名組別 → 該組學生被踢回加入畫面」。
- `sf1-class.puml`：`GroupRegistry.removeGroup/renameGroup` 改為回傳被踢回成員；新增 `SessionRegistry.removeGroupMembers()`、
  `PhaseBroadcaster.notifyKicked()`、`KickNotice`、`KickReason`；移除「該組無成員才可修改」的限制註解。
- `system-component.puml`：新增 `GroupRegistry → PhaseBroadcaster`（踢回被移除／改名組別的成員）。
- 共用鎖與階段檢查責任（後續修正）：`sf1-class.puml` 新增 `AppState.activityLock`，`ActivityPhaseManager` 與 `GroupRegistry`
  皆依賴它；`sf1-sequence.puml` 第 6 段改為涵蓋新增／移除／改名，並由 `GroupRegistry` 在鎖內檢查「準備中」，
  不通過回 `PHASE_LOCKED`。API 層只檢查老師身分，不檢查階段。

### 圖表調整（`/speckit-analyze` 修正）

- **老師身分檢查**：統一由 API 層 `require_teacher`（`backend/app/deps.py`）負責。`sf1-sequence.puml` 第 3、4 段改為
  API 先 `isTeacher`，非老師回 403，之後才呼叫 `ActivityPhaseManager`；`sf1-class.puml` 移除
  `ActivityPhaseManager ..> SessionRegistry : 驗證老師身分`，`openAnswering`／`endAnswering`／`publishResult` 不再帶 session 參數。
- **加入後的人數廣播**：統一由 `GroupRegistry.join()` 呼叫 `broadcastGroupCounts()`（時序圖第 2 段）。
- **類別圖與任務對齊**：補上 `SessionRegistry.connectedSessions()`、`teacherSessions()`、`memberCount(groupCode)`、
  `sweepExpired(now)`；`GroupRegistry.find()`；`AppState` 持有 `activity`、各 registry、`broadcaster`、`phaseManager`、
  `questionCountProvider` 與 `activityLock`；新增 domain 型別 `GroupSummary`；移除未使用的 `ClientSession.notify()` 與
  `Activity.getPhase()`（`Activity.phase` 改為公開屬性）。
- 時序圖第 3 段改為先檢查階段、再檢查題目數，與轉換表「起始階段 → guard」的順序一致；總標題補上「新增」。
- 已執行 `java -jar plantuml.jar "./diagrams/*.puml"` 重新產生全部 PNG。

## Project Structure

### Documentation (this feature)

```text
specs/001-login-group-phase-sync/
├── plan.md              # 本文件
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1（啟動、測試、人工驗證、圖表一致性檢查）
├── contracts/
│   ├── http-api.md      # Phase 1
│   └── websocket.md     # Phase 1
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2（/speckit-tasks 產生）
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml                 # uv 管理；fastapi、uvicorn[standard]、pytest、httpx
├── app/
│   ├── main.py                    # create_app()：掛載 routers、ws、錯誤處理、背景清理工作
│   ├── config.py                  # 示範帳密（僅供本機示範）、逾時秒數、VIBE_DEV_QUESTION_COUNT
│   ├── errors.py                  # AppError 與錯誤代碼 → {"error": {code, message}}
│   ├── state.py                   # AppState（活動狀態儲存＋共用 activity_lock）＋ FastAPI 依賴
│   ├── deps.py                    # 取得目前 session、require_teacher（老師身分只在 API 層檢查）
│   ├── domain/                    # 純資料與規則，不相依 FastAPI
│   │   ├── phase.py               # ActivityPhase、PhaseTransition 轉換表
│   │   ├── activity.py            # Activity、PhaseChangeResult、PhaseChangeNotice
│   │   ├── session.py             # ClientSession、TeacherSession、StudentMember
│   │   └── group.py               # Group
│   ├── services/
│   │   ├── teacher_auth.py        # TeacherAccount、TeacherAuthService
│   │   ├── session_registry.py
│   │   ├── group_registry.py      # GroupRegistry（取得 AppState.activity_lock，在鎖內檢查「準備中」）
│   │   ├── phase_manager.py       # ActivityPhaseManager（取得 AppState.activity_lock）
│   │   ├── broadcaster.py         # PhaseBroadcaster
│   │   └── question_count.py      # QuestionCountProvider 介面、Zero/Fixed 替身
│   ├── api/
│   │   ├── schemas.py             # Pydantic 請求與回應模型（camelCase 別名）
│   │   ├── ws.py                  # /ws 即時通知通道
│   │   └── routers/
│   │       ├── auth.py            # /api/auth
│   │       ├── students.py        # /api/students
│   │       ├── activity.py        # /api/activity
│   │       └── groups.py          # /api/groups
│   │       # 預留：questions.py (SF2)、submissions.py (SF3)、results.py (SF4)、exports.py (SF5)
│   └── integrations/              # 預留：Google Sheets 讀寫 (SF2/SF5)
└── tests/
    ├── conftest.py                # 每個測試建立全新 AppState；題目數替身
    ├── unit/                      # 狀態機、組別比對與驗證、註冊表逾時
    ├── api/                       # HTTP 合約（contracts/http-api.md）
    └── ws/                        # WebSocket 合約、廣播、多連線同步

frontend/
├── package.json                   # react、react-dom、react-router；vite、vitest、@testing-library/react、jsdom
├── vite.config.ts                 # proxy：/api、/ws → 127.0.0.1:8000；vitest 設定
├── index.html
└── src/
    ├── main.tsx
    ├── App.tsx                    # 路由：/ → 學生加入；/teacher → 老師登入
    ├── api/
    │   ├── http.ts                # fetch 包裝、Bearer token、錯誤格式解析
    │   └── types.ts               # 與合約一致的型別（Phase、GroupSummary、訊息）
    ├── sync/
    │   └── PhaseSyncClient.ts     # 階段同步用戶端：WS 連線、auth、重連、訊息分派（含 kicked / 4410）
    ├── session/
    │   └── SessionProvider.tsx    # 記憶體中的身分與目前階段（Context），禁止瀏覽器儲存；
    │                              # 收到踢回時清除身分並導回加入畫面顯示提示
    ├── features/
    │   ├── teacher-auth/          # 老師登入畫面
    │   ├── teacher-console/       # 階段控制、組別清單與人數、組別編輯
    │   ├── student-join/          # 組別加入畫面
    │   ├── student-activity/      # 學生活動畫面（階段顯示；SF3/SF4 在此擴充作答與結果）
    │   # 預留：question-import/ (SF2)、answering/ (SF3)、result-review/ (SF4)、export/ (SF5)
    ├── shared/
    │   └── components/            # PhaseBadge、ErrorMessage 等共用元件
    └── test/
        └── setup.ts
```

**Structure Decision**: 採用前後端分離的 Web application 結構（`backend/`、`frontend/`）。
後端分為 `domain`（規則）、`services`（類別圖中的服務）、`api`（HTTP 與 WebSocket）三層。後續子功能新增 router、
service、`AppState` 欄位即可，不需修改子功能 1 的既有模組。前端依功能分資料夾，所有畫面共用單一 `PhaseSyncClient`。

## Complexity Tracking

沒有違反 constitution 的項目，此節不需填寫。
