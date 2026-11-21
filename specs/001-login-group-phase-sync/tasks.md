---

description: "Task list for 子功能 1 — 登入、組別加入與活動階段同步"
---

# Tasks: 子功能 1 — 登入、組別加入與活動階段同步

**Input**: Design documents from `/specs/001-login-group-phase-sync/`

**Prerequisites**: [plan.md](./plan.md)、[spec.md](./spec.md)、[research.md](./research.md)、[data-model.md](./data-model.md)、
[contracts/http-api.md](./contracts/http-api.md)、[contracts/websocket.md](./contracts/websocket.md)、[quickstart.md](./quickstart.md)；
藍圖 `diagrams/system-component.puml`、`diagrams/sf1-class.puml`、`diagrams/sf1-sequence.puml`

**Tests**: 使用者要求自動測試（後端 pytest、前端 Vitest）與人工驗證，因此每個 User Story 都先寫測試、確認失敗，再實作。

**Organization**: 依 spec 的 User Story 分組：US1 老師登入（P1）、US2 學生以組別代碼加入（P1）、
US3 老師切換階段並即時同步（P1）、US4 老師檢視與管理組別（含踢回，P2）。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 可平行執行（不同檔案、不依賴未完成的任務）
- **[Story]**: 所屬 User Story（US1–US4）
- 每個任務都寫明檔案路徑

## Path Conventions

- 後端：`backend/app/`、`backend/tests/`（Python，套件以 `app` 為根）
- 前端：`frontend/src/`（React + TypeScript，測試與元件同目錄，`*.test.ts(x)`）
- 後端指令在 `backend/` 下以 `uv run ...` 執行；前端指令在 `frontend/` 下以 `npm ...` 執行

## 全域實作約束（每個任務都適用）

- **不得**使用 Cookie、`localStorage`、`sessionStorage`、IndexedDB；身分只存在 React 記憶體（FR-004、research R1）。
- 學生端 API 回應與 WebSocket 訊息**不得**含其他組別資訊（FR-011、原則 II）。
- 錯誤回應一律為 `{"error": {"code", "message"}}`，`message` 使用 [http-api.md](./contracts/http-api.md) 錯誤代碼表中的原文。
- 階段切換與組別新增／移除／改名共用 `AppState.activity_lock`；組別修改的「是否為準備中」**只**由 `GroupRegistry` 在鎖內檢查，
  router 不檢查階段（research R4、R11）。
- 類別與方法名稱對應 `diagrams/sf1-class.puml`（Python 以 snake_case 對應 camelCase）。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 建立前後端專案骨架與工具設定

- [X] T001 建立後端套件骨架：`backend/app/__init__.py`、`backend/app/domain/__init__.py`、`backend/app/services/__init__.py`、`backend/app/api/__init__.py`、`backend/app/api/routers/__init__.py`、`backend/app/integrations/__init__.py`（內含註解「預留：Google Sheets 讀寫 (SF2/SF5)」），以及 `backend/tests/unit/`、`backend/tests/api/`、`backend/tests/ws/` 目錄（各含 `__init__.py`）
- [X] T002 建立 `backend/pyproject.toml`（由 uv 管理）：`requires-python = ">=3.12"`；相依 `fastapi`、`uvicorn[standard]`；dev 相依 `pytest`、`httpx`、`anyio`；`[tool.pytest.ini_options]` 設定 `testpaths = ["tests"]`；執行 `uv sync` 產生 `backend/uv.lock`
- [X] T003 [P] 以 Vite React TypeScript 範本建立 `frontend/`（`frontend/package.json`、`frontend/index.html`、`frontend/tsconfig.json`、`frontend/src/main.tsx`）；相依 `react`、`react-dom`、`react-router-dom`；dev 相依 `vite`、`@vitejs/plugin-react`、`typescript`、`vitest`、`jsdom`、`@testing-library/react`、`@testing-library/user-event`、`@testing-library/jest-dom`；`package.json` scripts：`dev`、`build`、`test`（`vitest run`）；刪除範本附帶的示範元件與樣式
- [X] T004 [P] 設定 `frontend/vite.config.ts`：dev server port 5173；proxy `/api` → `http://127.0.0.1:8000`、`/ws` → `ws://127.0.0.1:8000`（`ws: true`）；Vitest `environment: "jsdom"`、`setupFiles: ["src/test/setup.ts"]`、`globals: true`
- [X] T005 [P] 在根目錄 `.gitignore` 補上 `.pytest_cache/`、`frontend/coverage/`、`*.tsbuildinfo`（`node_modules/`、`.venv/`、`dist/` 已存在，勿重複）

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 所有 User Story 共用的領域模型、狀態容器、錯誤格式、WebSocket 通道與前端同步基礎

**⚠️ CRITICAL**: 本階段完成前不可開始任何 User Story

### 後端基礎

- [X] T006 [P] 實作 `backend/app/config.py`：`DEMO_TEACHER_ACCOUNT = "T001"`、`DEMO_TEACHER_PASSWORD = "T001"`（旁註「僅供本機示範使用，不得用於實際環境」）；`DEFAULT_GROUP_CODES = ["Group1", …, "Group10"]`；`PENDING_TIMEOUT_SECONDS = 10`、`DISCONNECT_GRACE_SECONDS = 10`、`WS_AUTH_TIMEOUT_SECONDS = 5`、`MAX_GROUP_CODE_LENGTH = 32`；讀取環境變數 `VIBE_DEV_QUESTION_COUNT`（未設定為 `None`，非整數時啟動失敗並說明）
- [X] T007 [P] 實作 `backend/app/errors.py`：`AppError(code, status, message, extra=None)`；以 [http-api.md](./contracts/http-api.md) 錯誤代碼表定義 10 個代碼與 HTTP 狀態、訊息原文（`INVALID_CREDENTIALS` 401「帳號或密碼錯誤」、`UNAUTHENTICATED` 401、`FORBIDDEN` 403、`EMPTY_GROUP_CODE` 422「請輸入組別代碼」、`GROUP_NOT_FOUND` 404、`NO_QUESTIONS` 409「尚未匯入題目，無法開啟搶答」、`INVALID_TRANSITION` 409「目前階段為「{階段}」，無法執行此操作」、`PHASE_LOCKED` 409「只有在「準備中」才能修改組別代碼」、`INVALID_GROUP_CODE` 422、`DUPLICATE_GROUP_CODE` 409）；`register_error_handlers(app)` 將 `AppError` 轉為 `{"error": {"code", "message"}}`（`extra` 合併進 `error`，例如 `phase`），並把 FastAPI `RequestValidationError` 轉成同格式
- [X] T008 [P] 實作 `backend/app/domain/phase.py`：`ActivityPhase` enum（`PREPARING`、`ANSWERING`、`ENDED`、`RESULT_PUBLISHED`，各附顯示名稱 準備中／搶答中／已結束／結果已公布）；`PhaseTransition(action, source, target, guards)`；轉換表 `TRANSITIONS` 只含 `open_answering`（PREPARING→ANSWERING，guard：題目數 > 0）、`end_answering`（ANSWERING→ENDED）、`publish_result`（ENDED→RESULT_PUBLISHED）；`ActivityPhase.can_transition_to(next)`；`RESULT_PUBLISHED` 無任何出邊（終止階段）
- [X] T009 [P] 實作 `backend/app/domain/activity.py`：`Activity`（`phase` 初始 `PREPARING`、`phase_changed_at` 取伺服器 UTC 時間、`transition_to(next)`）、`PhaseChangeResult(accepted, phase, reason)`、`PhaseChangeNotice(phase, changed_at)`
- [X] T010 [P] 實作 `backend/app/domain/session.py`：`SessionStatus`（`PENDING`、`CONNECTED`、`DISCONNECTED`）；抽象 `ClientSession(session_id, role, status, connected_at, status_changed_at, websocket)`；`TeacherSession`；`StudentMember(group_code, joined_at)`；`KickReason`（`GROUP_REMOVED`、`GROUP_RENAMED`）；`KickNotice(reason, new_code, message)`，訊息固定為「該組別已被移除」與「組別代碼已變更為 {new_code}，請以新代碼重新加入」
- [X] T011 [P] 實作 `backend/app/domain/group.py`：`Group(code)`、`matches(input)` 以 `input.strip().casefold() == code.casefold()` 比對（FR-007）；domain 摘要型別 `GroupSummary(code: str, member_count: int)`（不依賴 API 層）
- [X] T012 實作 `backend/app/services/session_registry.py` 的 `SessionRegistry`：以 `secrets.token_urlsafe(32)` 產生 `session_id`；`register`、`remove`、`get`、`is_teacher`、`all_sessions`、`connected_sessions`、`teacher_sessions`、`member_count(group_code)`、`attach_websocket`（→ CONNECTED）、`mark_disconnected`（→ DISCONNECTED）、`sweep_expired(now)`（移除 PENDING 超過 10 秒、DISCONNECTED 超過 10 秒者並回傳被移除者）、`remove_group_members(code)`（移除並回傳該組所有成員，不論狀態）；時間來源可注入以利測試（依賴 T010）
- [X] T013 實作 `backend/app/services/group_registry.py` 的 `GroupRegistry` 基礎部分：以 `DEFAULT_GROUP_CODES` 初始化並保持新增順序；`find(code)`（去除前後空白、不分大小寫）；`list_with_member_counts()` 回傳 domain 的 `list[GroupSummary]`（`app.domain.group.GroupSummary`，**不**使用 `api/schemas.py` 的型別），人數由 `SessionRegistry.member_count(group_code)` 即時計算——**PENDING、CONNECTED、DISCONNECTED 的成員都計入，從註冊表移除後才扣除**（新增／移除／改名留到 US4，加入留到 US2）（依賴 T011、T012）
- [X] T014 實作 `backend/app/services/broadcaster.py` 的 `PhaseBroadcaster` 基礎部分：`broadcast(notice)` 以 `asyncio.gather` 對所有 CONNECTED 連線送出 `{"type":"phase_changed","phase","changedAt"}`；`broadcast_group_counts()` **只送老師連線** `{"type":"groups_updated","groups":[...]}`；單一連線送出失敗時標記為 DISCONNECTED 而不中斷其他連線（`notify_kicked` 留到 US4）（依賴 T012、T013）
- [X] T015 [P] 實作 `backend/app/services/question_count.py`：`QuestionCountProvider` Protocol（`get_question_count() -> int`）、`ZeroQuestionCountProvider`（恆為 0）、`FixedQuestionCountProvider(n)`；`build_question_count_provider(config)`：設定 `VIBE_DEV_QUESTION_COUNT` 時回傳 Fixed，否則 Zero（檔頭註明子功能 2 完成後改由題庫提供並移除此環境變數）
- [X] T016 實作 `backend/app/state.py` 的 `AppState`：持有 `activity`、`session_registry`、`group_registry`、`broadcaster`、`question_count_provider`，以及**唯一**的 `activity_lock: asyncio.Lock`（階段切換與組別新增／移除／改名共用）；`get_state(request)` FastAPI 依賴從 `app.state` 取出；每次 `create_app()` 建立全新 `AppState`（依賴 T009、T012–T015）
- [X] T017 實作 `backend/app/deps.py`：`get_current_session` 解析 `Authorization: Bearer <token>`，缺少或查無 → `UNAUTHENTICATED`；`require_teacher` 非老師 → `FORBIDDEN`；**不讀取** Cookie（依賴 T007、T016）
- [X] T018 [P] 建立 `backend/app/api/schemas.py`：Pydantic v2 共用基底（`alias_generator` 轉 camelCase、`populate_by_name=True`）、API 回應模型 `GroupSummaryOut(code, member_count→memberCount)` 與轉換函式 `to_group_summary_out(domain_summary)`（由 domain 的 `GroupSummary` 轉換，domain／service 不 import 本模組）、`ErrorBody`
- [X] T019 實作 `backend/app/api/ws.py` 的 `/ws` 即時通知通道（依 [websocket.md](./contracts/websocket.md)）：accept 後 5 秒內未收到 `{"type":"auth","token"}` 或 token 無效 → 以 4401 關閉；同一 token 已有 CONNECTED 連線 → 舊連線以 4409 關閉；認證成功呼叫 `attach_websocket` 並送 `snapshot`（老師：`role`、`phase`、`groups`；學生：`role`、`phase`、`group`，**不含**其他組別）；回應 `ping` → `pong`；以 1000/1001 關閉 → 立即 `remove` 並 `broadcast_group_counts()`；其他關閉碼 → `mark_disconnected`（依賴 T014、T016）
- [X] T020 實作 `backend/app/main.py` 的 `create_app()`：建立 `AppState`、`register_error_handlers`、掛載 `/ws`；以 lifespan 啟動每秒一次的背景清理工作呼叫 `sweep_expired`，有成員被移除時 `broadcast_group_counts()`；模組層級 `app = create_app()` 供 `uvicorn app.main:app` 使用（routers 由各 User Story 加入）（依賴 T017、T019）
- [X] T021 建立 `backend/tests/conftest.py`：`app` fixture（每個測試呼叫 `create_app()` 取得全新 `AppState`）、`client` fixture（`TestClient`）、`state` fixture、`set_question_count(n)` fixture（以 `FixedQuestionCountProvider` 覆寫）、`make_teacher_session()`／`make_student_session(group)` 直接在 `SessionRegistry` 建立 session 的輔助函式（讓各 Story 的測試不互相依賴）、可控時鐘 fixture
- [X] T022 [P] 撰寫 `backend/tests/unit/test_phase.py`：轉換表只允許三條轉換；`RESULT_PUBLISHED` 無出邊；`PREPARING` 不能直接到 `ENDED`；`ENDED` 不能回 `ANSWERING`
- [X] T023 [P] 撰寫 `backend/tests/unit/test_group.py` 與 `backend/tests/unit/test_session_registry.py`：`matches` 去空白與不分大小寫；token 唯一且長度足夠；PENDING／DISCONNECTED 10 秒逾時被 `sweep_expired` 移除；DISCONNECTED 10 秒內 `attach_websocket` 可恢復；`remove_group_members` 只移除該組
- [X] T024 [P] 撰寫 `backend/tests/ws/test_ws_channel.py`：5 秒內未認證 → 4401（以 monkeypatch 縮短逾時）；無效 token → 4401；`ping` → `pong`；同 token 第二條連線使第一條以 4409 關閉；以 1000 關閉後 session 立即移除

### 前端基礎

- [X] T025 [P] 建立 `frontend/src/api/types.ts`：`Phase` 型別與中文顯示名稱對照（準備中／搶答中／已結束／結果已公布）、`GroupSummary`、`ApiErrorBody`、WebSocket 訊息聯集型別（`snapshot`、`phase_changed`、`groups_updated`、`kicked`、`pong`）、關閉碼常數 `4401`、`4409`、`4410`
- [X] T026 [P] 實作 `frontend/src/api/http.ts`：`apiFetch(path, {method, body, token})` 以 `Authorization: Bearer` 帶 token、`credentials: "omit"`；非 2xx 時解析 `{"error":{code,message}}` 拋出 `ApiError(code, message, extra)`
- [X] T027 實作 `frontend/src/sync/PhaseSyncClient.ts`（組件圖「階段同步用戶端」）：`connect(token)` 開 `/ws` 後先送 `auth`；分派 `snapshot`、`phase_changed`、`groups_updated` 給註冊的 handler；每 20 秒送 `ping`；異常關閉時以 1、2、4 秒間隔重連，累計超過 10 秒則呼叫 `onSessionInvalid`；4401 → `onSessionInvalid`；4409 → `onReplaced`（不重連）；`close()` 主動結束（`kicked`／4410 留到 US4）（依賴 T025）
- [X] T028 實作 `frontend/src/session/SessionProvider.tsx`：React Context 保存 `{role, token, group, phase, groups, notice}`，**只存在記憶體**；提供 `startTeacherSession(loginResponse)`、`startStudentSession(joinResponse)`、`clearSession(notice?)`；建立並持有 `PhaseSyncClient`，收到 `snapshot`／`phase_changed` 更新 `phase`、收到 `groups_updated` 更新 `groups`；`onSessionInvalid` 時清除身分並設定 notice「連線已失效，請重新登入或加入」（依賴 T026、T027）
- [X] T029 [P] 建立 `frontend/src/shared/components/PhaseBadge.tsx`（顯示階段中文名稱）與 `frontend/src/shared/components/ErrorMessage.tsx`（`role="alert"` 顯示訊息）
- [X] T030 實作 `frontend/src/App.tsx` 與 `frontend/src/main.tsx`：`SessionProvider` 包住 `BrowserRouter`；路由 `/`（學生入口）與 `/teacher`（老師入口），各入口元件先以佔位元件表示，由 US1／US2 取代（依賴 T028、T029）
- [X] T031 [P] 建立 `frontend/src/test/setup.ts`（載入 `@testing-library/jest-dom`）與 `frontend/src/test/fakeWebSocket.ts`（可程式控制的假 WebSocket：記錄送出訊息、模擬收到訊息、模擬以指定關閉碼關閉；測試時替換 `globalThis.WebSocket`）
- [X] T032 [P] 撰寫 `frontend/src/sync/PhaseSyncClient.test.ts`：連線後第一則訊息為 `auth`；`phase_changed` 會呼叫 handler；異常關閉會依序重連；4401 呼叫 `onSessionInvalid`；4409 呼叫 `onReplaced` 且不重連

**Checkpoint**: 基礎完成——`uv run pytest` 與 `npm test` 的基礎測試通過，可開始各 User Story

---

## Phase 3: User Story 1 - 老師登入 (Priority: P1) 🎯 MVP

**Goal**: 老師以示範帳密登入進入控制台並看到目前階段；帳密錯誤顯示「帳號或密碼錯誤」；每個新分頁都要重新登入；可多分頁同時登入（FR-001～FR-004a）

**Independent Test**: 全新分頁開 `/teacher`，以 `T001`/`T001` 登入看到控制台與「準備中」；以錯誤或空白帳密登入看到「帳號或密碼錯誤」；重新整理回到登入畫面

### Tests for User Story 1 ⚠️

> 先寫測試並確認失敗，再實作

- [X] T033 [P] [US1] 撰寫 `backend/tests/api/test_auth.py`：`POST /api/auth/teacher/login` 正確帳密 → 200，含 `sessionToken`、`role="teacher"`、`phase="PREPARING"`、10 組 `groups`；錯誤密碼、錯誤帳號、兩欄空白 → 401 `INVALID_CREDENTIALS` 且 `message` 為「帳號或密碼錯誤」；回應不含 `Set-Cookie`；連續登入兩次取得兩個不同且都有效的 token（FR-004a）
- [X] T034 [P] [US1] 撰寫 `backend/tests/ws/test_teacher_snapshot.py`：以老師 token 認證 WebSocket 後收到 `snapshot`，`role="teacher"`、含 `phase` 與 `groups`
- [X] T035 [P] [US1] 撰寫 `frontend/src/features/teacher-auth/TeacherLoginPage.test.tsx`：錯誤帳密顯示「帳號或密碼錯誤」並留在登入畫面；成功後呼叫 `startTeacherSession` 並顯示控制台與 PhaseBadge「準備中」

### Implementation for User Story 1

- [X] T036 [US1] 實作 `backend/app/services/teacher_auth.py`：`TeacherAccount.verify(account, password)` 兩欄皆以 `secrets.compare_digest` 比對 `config` 的示範帳密，任一不符或空白回傳 False；`TeacherAuthService.login()` 驗證失敗拋 `INVALID_CREDENTIALS`，成功建立 `TeacherSession`（PENDING）並 `register`
- [X] T037 [US1] 在 `backend/app/api/schemas.py` 新增 `TeacherLoginRequest(account, password)`、`TeacherLoginResponse(session_token, role, phase, groups)`，並實作 `backend/app/api/routers/auth.py` 的 `POST /api/auth/teacher/login`；在 `backend/app/main.py` 掛載此 router（依賴 T036）
- [X] T038 [US1] 實作 `frontend/src/features/teacher-auth/TeacherLoginPage.tsx`：帳號、密碼輸入框與送出按鈕；呼叫登入 API，失敗以 `ErrorMessage` 顯示 `message`，成功呼叫 `startTeacherSession`；頁面註明「示範帳密僅供本機示範使用」
- [X] T039 [US1] 實作 `frontend/src/features/teacher-console/TeacherConsole.tsx` 外框：顯示「老師控制台」標題與 `PhaseBadge`（目前階段隨 `phase_changed` 更新）；保留放置階段控制（US3）與組別面板（US4）的區塊
- [X] T040 [US1] 在 `frontend/src/App.tsx` 將 `/teacher` 佔位元件換成：無老師身分 → `TeacherLoginPage`；有老師身分 → `TeacherConsole`（依賴 T038、T039）

**Checkpoint**: US1 可獨立運作與測試

---

## Phase 4: User Story 2 - 學生以組別代碼加入 (Priority: P1)

**Goal**: 學生輸入組別代碼加入，看到自己組別與目前階段；不存在或空白代碼有明確錯誤；同組可多人；任何階段皆可加入；看不到他組資訊（FR-005～FR-011）

**Independent Test**: 三個分頁分別以 `Group1`、` group1 `、`Group2` 加入皆成功並顯示正式寫法；`Group99` 顯示「組別代碼不存在」；空白顯示「請輸入組別代碼」

### Tests for User Story 2 ⚠️

- [X] T041 [P] [US2] 撰寫 `backend/tests/api/test_students_join.py`：`POST /api/students/join` 有效代碼 → 200，`group` 為正式寫法（輸入 `" group3 "` 回 `"Group3"`）；同代碼兩次 → 兩個不同 token；`Group99` → 404 `GROUP_NOT_FOUND`；空字串與純空白 → 422 `EMPTY_GROUP_CODE`；回應只含 `sessionToken`、`role`、`group`、`phase`（不含其他組別或人數）；四個階段都能加入（直接設定 `state.activity.phase`）；回應不含 `Set-Cookie`
- [X] T042 [P] [US2] 撰寫 `backend/tests/ws/test_student_channel.py`：學生 `snapshot` 只含 `role`、`phase`、`group`；其他學生加入時學生**不會**收到 `groups_updated`；老師會收到 `groups_updated` 且人數 +1；學生以 1001 關閉後老師收到人數 -1；異常中斷 10 秒內以同 token 重連會收到目前階段的 `snapshot`，逾時後重連 → 4401
- [X] T043 [P] [US2] 撰寫 `frontend/src/features/student-join/StudentJoinPage.test.tsx` 與 `frontend/src/features/student-activity/StudentActivityPage.test.tsx`：空白送出顯示「請輸入組別代碼」且不呼叫 API；API 回 `GROUP_NOT_FOUND` 時顯示其 `message`；成功後顯示組別與 PhaseBadge；學生畫面不顯示任何其他組別

### Implementation for User Story 2

- [X] T044 [US2] 在 `backend/app/services/group_registry.py` 實作 `join(code)`：去除空白後為空 → `EMPTY_GROUP_CODE`；查無 → `GROUP_NOT_FOUND`；建立 `StudentMember`（PENDING、`group_code` 為正式寫法、`joined_at` 伺服器時間）並 `register`；呼叫 `broadcaster.broadcast_group_counts()`；成員數不設上限（FR-008）
- [X] T045 [US2] 在 `backend/app/api/schemas.py` 新增 `JoinRequest(group_code)`、`JoinResponse(session_token, role, group, phase)`，並實作 `backend/app/api/routers/students.py` 的 `POST /api/students/join`；在 `backend/app/main.py` 掛載（依賴 T044）
- [X] T046 [US2] 實作 `frontend/src/features/student-join/StudentJoinPage.tsx`：組別代碼輸入框；前端先檢查空白並顯示「請輸入組別代碼」；呼叫加入 API，錯誤以 `ErrorMessage` 顯示；成功呼叫 `startStudentSession`；若 `SessionProvider.notice` 有值則在頁面上方顯示（供踢回或連線失效提示使用），輸入框保持空白
- [X] T047 [US2] 實作 `frontend/src/features/student-activity/StudentActivityPage.tsx`：顯示所屬組別與 `PhaseBadge`，各階段的說明文字（例如「等待老師開啟搶答」）；保留子功能 3／4 擴充作答與結果的區塊註解
- [X] T048 [US2] 在 `frontend/src/App.tsx` 將 `/` 佔位元件換成：無學生身分 → `StudentJoinPage`；有學生身分 → `StudentActivityPage`（依賴 T046、T047）

**Checkpoint**: US1、US2 皆可獨立運作

---

## Phase 5: User Story 3 - 老師切換活動階段並即時同步 (Priority: P1)

**Goal**: 老師「開啟搶答」「結束搶答」；未匯入題目時拒絕並提示；非法轉換與重複操作被拒；所有分頁 2 秒內同步（FR-012～FR-020）

**Independent Test**: 以 `VIBE_DEV_QUESTION_COUNT=3` 啟動，1 個老師分頁與數個學生分頁；老師開啟再結束搶答，所有分頁不需重新整理即依序顯示「搶答中」「已結束」；以預設啟動時開啟被拒並顯示「尚未匯入題目，無法開啟搶答」

### Tests for User Story 3 ⚠️

- [X] T049 [P] [US3] 撰寫 `backend/tests/unit/test_phase_manager.py`（使用 `pytest.mark.anyio`）：題目數 0 時 `open_answering` → `NO_QUESTIONS` 且階段不變；題目數 3 時成功並廣播；`end_answering` 只在 ANSWERING 成功；非法轉換 → `INVALID_TRANSITION` 並帶目前階段；`publish_result` 只在 ENDED 成功且之後任何轉換皆被拒；以 `asyncio.gather` 同時送出兩次 `open_answering` → 恰好一次 accepted（FR-018）；轉換期間 `state.activity_lock.locked()` 為 True
- [X] T050 [P] [US3] 撰寫 `backend/tests/api/test_activity.py`：`GET /api/activity/phase` 老師與學生皆可、無 token → 401；`POST /api/activity/phase/open-answering` 與 `end-answering`：200 `{"accepted":true,"phase":...}`、學生 token → 403 `FORBIDDEN`、無 token → 401、題目數 0 → 409 `NO_QUESTIONS`、階段不符 → 409 `INVALID_TRANSITION` 且 `error.phase` 為目前階段；不存在 `publish-result` 端點（404）
- [X] T051 [P] [US3] 撰寫 `backend/tests/ws/test_phase_broadcast.py`：1 個老師 + 30 個學生連線，開啟搶答後全部在 2 秒內收到 `phase_changed`（SC-003），且在 HTTP 回應前已送出；結束搶答同理；搶答中新加入的學生 `snapshot` 為 `ANSWERING`
- [X] T052 [P] [US3] 撰寫 `frontend/src/features/teacher-console/PhaseControls.test.tsx` 與擴充 `StudentActivityPage.test.tsx`：準備中只有「開啟搶答」可按、搶答中只有「結束搶答」可按、已結束與結果已公布皆不可按；API 回 `NO_QUESTIONS` 時顯示其訊息；假 WebSocket 送出 `phase_changed` 後學生畫面更新為新階段

### Implementation for User Story 3

- [X] T053 [US3] 實作 `backend/app/services/phase_manager.py` 的 `ActivityPhaseManager`：`open_answering()`、`end_answering()`、`publish_result()`、`current_phase()`，皆**不帶 session 參數、不檢查老師身分**（身分由 API 層 `require_teacher` 負責，對應類別圖與時序圖第 3、4 段）；每次轉換都 `async with state.activity_lock:` 查轉換表 → 檢查 guard（`question_count_provider.get_question_count() > 0`）→ `activity.transition_to` → `broadcaster.broadcast(PhaseChangeNotice)`，全部在鎖內完成；失敗拋 `NO_QUESTIONS` 或 `INVALID_TRANSITION`（附 `phase`）；在 `AppState` 中建立並持有此 manager（`backend/app/state.py`）
- [X] T054 [US3] 實作 `backend/app/api/routers/activity.py`：`GET /api/activity/phase`（任何有效 session）、`POST /api/activity/phase/open-answering`、`POST /api/activity/phase/end-answering`（以 `require_teacher` 檢查老師身分，這是唯一的身分檢查點，非老師回 403 `FORBIDDEN`，通過後才呼叫 `ActivityPhaseManager`）；不提供 `publish-result`（保留給子功能 4，檔內註解）；在 `backend/app/main.py` 掛載（依賴 T053）
- [X] T055 [US3] 實作 `frontend/src/features/teacher-console/PhaseControls.tsx`：「開啟搶答」「結束搶答」按鈕依目前階段啟用（FR-019）；呼叫對應 API，錯誤以 `ErrorMessage` 顯示；成功後畫面由 `phase_changed` 更新；放入 `TeacherConsole.tsx` 的階段控制區塊

**Checkpoint**: US1–US3 可獨立運作，跨分頁階段同步完成

---

## Phase 6: User Story 4 - 老師檢視與管理組別（含踢回） (Priority: P2)

**Goal**: 老師看到組別清單與即時人數；在「準備中」新增、移除、改名組別；移除或改名有成員的組別時，該組學生 2 秒內被踢回加入畫面並看到提示；非準備中一律 `PHASE_LOCKED`（FR-021～FR-024）

**Independent Test**: `Group1` 兩人、`Group2` 一人加入後老師看到對應人數；新增 `TeamA` 後可加入；將 `Group1` 改名為 `TeamC`，兩個分頁回到加入畫面顯示「組別代碼已變更為 TeamC，請以新代碼重新加入」；移除 `TeamC` 後成員看到「該組別已被移除」；其他組別不受影響

**依賴說明**：競態測試 T057 需要 US3 的 `ActivityPhaseManager`；前端任務需要 US1 的 `TeacherConsole` 與 US2 的 `StudentJoinPage`。

### Tests for User Story 4 ⚠️

- [ ] T056 [P] [US4] 撰寫 `backend/tests/unit/test_group_registry.py`（`pytest.mark.anyio`，直接呼叫 `GroupRegistry`，不經過 API）：`add_group`／`rename_group` 新代碼「去除空白後非空，長度 ≤ 32」否則 `INVALID_GROUP_CODE`；與既有代碼重複（不分大小寫）→ `DUPLICATE_GROUP_CODE`，但改名為自己的大小寫變體（`Group1`→`GROUP1`）允許且仍踢回成員；不存在 → `GROUP_NOT_FOUND`；**階段檢查**：將階段設為 `ANSWERING`、`ENDED`、`RESULT_PUBLISHED` 時 `add_group`、`remove_group`、`rename_group` 皆由 `GroupRegistry` 拋出 `PHASE_LOCKED` 且清單不變；檢查發生時 `state.activity_lock.locked()` 為 True；移除／改名有成員的組別成功，回傳該組成員且他們已從 `SessionRegistry` 移除，其他組別成員不受影響
- [ ] T057 [P] [US4] 撰寫 `backend/tests/unit/test_activity_lock_race.py`（`pytest.mark.anyio`）「改名進行中開啟搶答」競態測試：以可控的 `asyncio.Event` 讓 `broadcaster.notify_kicked` 在改名流程中暫停（此時改名仍持有 `activity_lock`）；(a) 改名暫停時發出 `open_answering`（題目數 3），斷言 `open_answering` 在改名釋放鎖前不會完成、改名最終成功、`open_answering` 之後才成功，且事件紀錄順序為「改名完成 → 階段轉為 ANSWERING」；(b) 反向：以暫停 `broadcaster.broadcast` 讓 `open_answering` 持有鎖，期間發出 `rename_group`，斷言改名在開啟完成後才執行並得到 `PHASE_LOCKED`、清單不變；(c) 斷言 `GroupRegistry` 與 `ActivityPhaseManager` 使用的是同一個 `state.activity_lock` 物件
- [ ] T058 [P] [US4] 撰寫 `backend/tests/api/test_groups.py`：`GET/POST/PATCH/DELETE /api/groups` 依 [http-api.md](./contracts/http-api.md)；學生 token → 403、無 token → 401；POST 回 201 與更新後清單；PATCH／DELETE 回 `groups` 與 `kickedMembers`；非準備中時三個端點皆回 409 `PHASE_LOCKED`（來自 `GroupRegistry`）；以 monkeypatch 確認 router 未自行讀取階段（例如將 `GroupRegistry` 換成記錄呼叫的替身，非準備中時仍會被呼叫）；被踢回的學生 token 呼叫 `GET /api/activity/phase` → 401 `UNAUTHENTICATED`
- [ ] T059 [P] [US4] 撰寫 `backend/tests/ws/test_kicked.py`：移除 `Group1` → 該組每個連線先收到 `{"type":"kicked","reason":"GROUP_REMOVED","message":"該組別已被移除"}` 再以 4410 關閉；改名 → `reason="GROUP_RENAMED"`、`newCode`、`message`「組別代碼已變更為 TeamC，請以新代碼重新加入」；其他組別學生在此期間收不到任何訊息；老師收到 `groups_updated`；`kicked` 在 HTTP 回應前已送出；**計時斷言**：從送出 PATCH／DELETE 起，到該組每個連線收到 `kicked` 並被以 4410 關閉為止，皆在 2 秒內（SC-009，以 `time.monotonic()` 量測）；被踢回的 token 重新認證 WebSocket → 4401
- [ ] T060 [P] [US4] 撰寫 `frontend/src/features/teacher-console/GroupPanel.test.tsx`：顯示各組代碼與人數並隨 `groups_updated` 更新；新增、改名、移除呼叫對應 API；`PHASE_LOCKED`、`DUPLICATE_GROUP_CODE`、`INVALID_GROUP_CODE` 顯示其訊息；非準備中時編輯控制項停用；按下移除或改名先出現確認對話框（顯示該組人數與「已連線學生會被踢回加入畫面」），取消時不呼叫 API（spec User Story 4 情境 9）
- [ ] T061 [P] [US4] 撰寫 `frontend/src/session/kicked.test.tsx`：學生在活動畫面時假 WebSocket 送出 `kicked`（GROUP_RENAMED）並以 4410 關閉 → 回到加入畫面、顯示「組別代碼已變更為 TeamC，請以新代碼重新加入」、身分已清除、輸入框空白、不再重連；只收到 4410 沒有 `kicked` → 顯示「所屬組別已變更，請重新加入」

### Implementation for User Story 4

- [ ] T062 [US4] 在 `backend/app/services/broadcaster.py` 實作 `notify_kicked(members, notice)`：只對傳入成員中 CONNECTED 者送出 `{"type":"kicked","reason","newCode"(僅改名),"message"}`，接著以 4410 關閉連線
- [ ] T063 [US4] 在 `backend/app/services/group_registry.py` 實作 `add_group`、`remove_group`、`rename_group`：皆 `async with state.activity_lock:`，在鎖內由 `GroupRegistry` 呼叫 `phase_manager.current_phase()` 檢查是否為 `PREPARING`，否則拋 `PHASE_LOCKED`；驗證規則照 [data-model.md](./data-model.md)（「去除空白後非空，長度 ≤ 32」「不得與既有代碼重複（不分大小寫；改名為自己的大小寫變體除外）」「組別必須存在」）；移除／改名**不檢查成員數**，在第一次送出通知前同步完成「更新清單 → `session_registry.remove_group_members(code)`」，再 `notify_kicked`、`broadcast_group_counts()`，回傳被踢回成員（依賴 T053、T062）
- [ ] T064 [US4] 在 `backend/app/api/schemas.py` 新增 `GroupCreateRequest(code)`、`GroupRenameRequest(new_code)`、`GroupsResponse(groups, kicked_members?)`，並實作 `backend/app/api/routers/groups.py`：`GET /api/groups`、`POST /api/groups`（201）、`PATCH /api/groups/{code}`、`DELETE /api/groups/{code}`，全部只用 `require_teacher`，**不檢查階段**；在 `backend/app/main.py` 掛載（依賴 T063）
- [ ] T065 [US4] 擴充 `frontend/src/sync/PhaseSyncClient.ts` 與 `frontend/src/session/SessionProvider.tsx`：收到 `kicked` 時停止重連並以 `message` 呼叫 `clearSession(notice)`；4410 且先前未收到 `kicked` 時以「所屬組別已變更，請重新加入」呼叫 `clearSession`；清除後學生回到 `/` 的 `StudentJoinPage` 顯示提示
- [ ] T066 [US4] 實作 `frontend/src/features/teacher-console/GroupPanel.tsx`：列出組別代碼與即時人數（來自登入回應、`snapshot` 與 `groups_updated`）；新增輸入框、每列的改名與移除操作；非準備中時停用；錯誤以 `ErrorMessage` 顯示；按下移除或改名時先顯示確認對話框，告知該組目前人數與「已連線學生會被踢回加入畫面」，確認後才呼叫 API、取消則不變（spec User Story 4 情境 9）；放入 `TeacherConsole.tsx` 的組別面板區塊

**Checkpoint**: 全部 User Story 完成

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: 跨 Story 的驗證、文件與原則檢核

- [ ] T067 [P] 撰寫 `frontend/src/test/noBrowserStorage.test.tsx`（不使用 Cookie 與 localStorage 驗證）：以 spy 監看 `Storage.prototype.setItem`／`getItem`、`document.cookie` 的 setter／getter、`indexedDB.open`，依序跑完老師登入、學生加入、階段更新、被踢回流程，斷言呼叫次數皆為 0；並以靜態掃描讀取 `frontend/src/**/*.{ts,tsx}`（排除 `*.test.*` 與 `src/test/`），若出現 `localStorage`、`sessionStorage`、`document.cookie`、`indexedDB` 即測試失敗
- [ ] T068 [P] 撰寫 `backend/tests/api/test_no_cookies.py`：對所有端點（登入、加入、取得階段、開啟／結束搶答、組別 CRUD）的成功與失敗回應斷言沒有 `Set-Cookie` 標頭；只帶 `Cookie` 標頭而沒有 Bearer token 的請求一律 401 `UNAUTHENTICATED`
- [ ] T069 [P] 撰寫根目錄 `README.md`：專案簡介、前後端啟動指令（同 [quickstart.md](./quickstart.md) §2）、測試指令、示範帳密 `T001`/`T001` 並註明「僅供本機示範使用」、`VIBE_DEV_QUESTION_COUNT` 的用途與「子功能 2 完成後移除」
- [ ] T070 執行全部自動測試：`backend/` 下 `uv run pytest`、`frontend/` 下 `npm test`，全部通過；修正失敗項目
- [ ] T071 機敏資料檢查（原則 VI）：確認 repo 內沒有 `.env`、金鑰、`plantuml.jar`；除 `backend/app/config.py` 的示範帳密外沒有任何密碼或 token 字面值；結果記錄於 `specs/001-login-group-phase-sync/manual-verification.md`
- [ ] T072 人工驗證——跨分頁登入、加入與階段同步：依 [quickstart.md](./quickstart.md) §4 的 A（含 A12 以開發者工具確認 Cookie 與 Local/Session Storage 皆無本系統資料）、B、D、E 與 §5 逐步操作，將每一步的通過／失敗與備註、執行者、日期記錄於 `specs/001-login-group-phase-sync/manual-verification.md`。**計時與執行者**：由一位不熟悉系統的同學執行並記錄其姓名或代號；以碼錶記錄 A3 老師從開啟頁面到進入控制台的秒數（須 ≤ 30 秒，SC-001）、A4 學生從開啟頁面到看到組別與階段的秒數（須 ≤ 15 秒，SC-002），以及本任務與 T073 合計的總耗時（須 ≤ 10 分鐘，SC-008）
- [ ] T073 人工驗證——組別管理與被踢回：依 [quickstart.md](./quickstart.md) §4 的 C1–C7 操作（改名與移除有成員的組別、確認提示文字、其他組別不受影響、舊代碼不可加入、新代碼可加入、舊 token 呼叫 API 得 401），記錄於 `specs/001-login-group-phase-sync/manual-verification.md`。**計時與執行者**：與 T072 同一位執行者並記錄姓名或代號、日期；以碼錶記錄 C3、C5 從老師確認操作到學生分頁顯示提示的秒數（須 ≤ 2 秒，SC-009），並記錄本任務耗時（計入 SC-008 的 10 分鐘總時限）
- [ ] T074 圖表與程式碼一致性驗證（constitution 原則 VIII）：依 [quickstart.md](./quickstart.md) §6 逐項比對——`diagrams/sf1-class.puml` 每個類別、屬性與方法都有對應的程式（含 `AppState.activityLock`、`GroupRegistry → AppState`、`notifyKicked`、`removeGroupMembers`、`KickNotice`／`KickReason`）；`diagrams/sf1-sequence.puml` 六段流程的呼叫順序與實作一致（特別是第 2 段由 `GroupRegistry.join()` 呼叫 `broadcastGroupCounts()`、第 3–4 段老師身分只在 API 層 `require_teacher` 檢查且 `ActivityPhaseManager` 在鎖內先檢查階段再檢查題目數、第 6 段「GroupRegistry 取得 activityLock → currentPhase() 檢查 → 踢回」，且 router 不檢查階段）；`diagrams/system-component.puml` 子功能 1 組件與相依方向一致。結果記錄於 `specs/001-login-group-phase-sync/diagram-consistency.md`；任何不一致須修正程式，或更新 `.puml` 後執行 `java -jar plantuml.jar "./diagrams/*.puml"` 重新產生 PNG

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**：無相依，可立即開始
- **Foundational (Phase 2)**：依賴 Setup，**阻擋所有 User Story**
- **US1、US2、US3（Phase 3–5）**：皆只依賴 Foundational，彼此可平行
- **US4（Phase 6）**：依賴 Foundational；後端 T063、競態測試 T057 依賴 US3 的 T053；前端 T065、T066 依賴 US1 的 T039 與 US2 的 T046
- **Polish (Phase 7)**：依賴全部 User Story；T074 必須在所有實作完成後最後執行

### User Story Dependencies

- **US1 (P1)**：Foundational 完成後即可開始，不依賴其他 Story
- **US2 (P1)**：Foundational 完成後即可開始，不依賴其他 Story
- **US3 (P1)**：Foundational 完成後即可開始；後端測試以 `make_teacher_session` 建立身分，不依賴 US1；前端 T055 放入 US1 的 `TeacherConsole`（若 US1 未完成，可先以獨立元件測試）
- **US4 (P2)**：見上方依賴說明

### Within Each User Story

- 先寫測試並確認失敗 → domain／service → router → 前端元件 → 接上路由
- 同一檔案的任務依序執行（例如 `group_registry.py`：T013 → T044 → T063；`broadcaster.py`：T014 → T062；`App.tsx`：T030 → T040 → T048）

### Parallel Opportunities

- Setup：T003、T004、T005 可平行
- Foundational：T006–T011、T015、T018 可平行；T022–T024 可平行；前端 T025、T026、T029、T031、T032 可平行
- 各 Story 內標 [P] 的測試任務可平行
- Foundational 完成後，US1、US2、US3 可由不同人平行進行

---

## Parallel Example: User Story 4

```text
# 同時撰寫 US4 的測試：
Task: "T056 test_group_registry.py — 驗證規則與 GroupRegistry 在鎖內的 PHASE_LOCKED 檢查"
Task: "T057 test_activity_lock_race.py — 改名進行中開啟搶答的競態測試"
Task: "T058 test_groups.py — 組別 API 合約，router 不檢查階段"
Task: "T059 test_kicked.py — kicked 訊息與 4410"
Task: "T060 GroupPanel.test.tsx"
Task: "T061 kicked.test.tsx"
```

## Parallel Example: User Story 1 與 User Story 2

```text
# Foundational 完成後，兩人分別進行：
Developer A: T033 → T034 → T035 → T036 → T037 → T038 → T039 → T040   (US1)
Developer B: T041 → T042 → T043 → T044 → T045 → T046 → T047 → T048   (US2)
```

---

## Implementation Strategy

### MVP First

1. 完成 Phase 1 Setup 與 Phase 2 Foundational
2. 完成 US1（老師登入）→ 驗證後即有可示範的入口
3. 完成 US2（學生加入）與 US3（階段同步）→ 達成子功能 1 的核心價值：所有分頁同步看到階段
4. **STOP and VALIDATE**：跑 `uv run pytest`、`npm test`，並以 quickstart §4 A、B、D 抽測

### Incremental Delivery

1. Setup + Foundational → 基礎就緒
2. + US1 → 老師可登入
3. + US2 → 學生可加入
4. + US3 → 階段即時同步（子功能 1 核心完成）
5. + US4 → 組別管理與踢回
6. Polish → 不使用 Cookie／localStorage 驗證、人工驗證、圖表一致性驗證

---

## Notes

- [P] = 不同檔案且不依賴未完成任務
- [Story] 標籤對應 spec 的 User Story，方便追溯
- 每個任務或一組相關任務完成後 commit
- 任何 checkpoint 都可停下來單獨驗證該 Story
- 避免：模糊任務、同檔案衝突、破壞 Story 獨立性的跨 Story 相依
