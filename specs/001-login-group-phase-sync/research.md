# Phase 0 Research: 子功能 1 — 登入、組別加入與活動階段同步

**Date**: 2026-11-21 | **Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

技術棧已由使用者指定（React、FastAPI、WebSocket、記憶體儲存、pytest、Vitest）。本文件記錄在此前提下
仍需決定的設計問題。Technical Context 中沒有遺留 NEEDS CLARIFICATION。

本機工具版本（2026-11-21 實測）：Python 3.14.7、Node.js 24.22.0、npm 11.19.1、uv 已安裝。

---

## R1. 不用 Cookie / localStorage 時，如何辨識每個分頁

- **Decision**: 登入或加入成功時，伺服器產生隨機的 **session token**（`secrets.token_urlsafe(32)`），
  只回傳給該分頁並存放在 React 的記憶體狀態（Context）中。之後的 HTTP 要求以
  `Authorization: Bearer <token>` 帶上；WebSocket 連線建立後，以第一則 `auth` 訊息帶上 token。
  token 即為類別圖中的 `ClientSession.sessionId`。
- **Rationale**: 記憶體狀態在重新整理或開新分頁時必然消失，天然滿足 FR-004「每個新分頁都是新成員」；
  不寫入 Cookie、`localStorage`、`sessionStorage`、IndexedDB。token 只在記憶體中，伺服器重啟即失效。
- **Alternatives considered**:
  - `sessionStorage`：雖然以分頁為單位，但重新整理後仍保留，違反 FR-004。
  - 全部改走 WebSocket（連線即身分）：最簡單，但偏離時序圖中「HTTP API 登入／加入，再建立即時通知通道」的設計。
  - token 放在 WebSocket URL query string：會出現在伺服器存取紀錄中；改用第一則訊息認證。

## R2. 階段同步機制

- **Decision**: 使用 FastAPI 原生 WebSocket 端點 `/ws`。伺服器只做**推送**（`phase_changed`、
  `groups_updated`、`session_expired`）；所有會改變狀態的操作（登入、加入、切換階段、編輯組別）
  一律走 HTTP API。`PhaseBroadcaster` 對 `SessionRegistry` 中所有已連上 WebSocket 的連線並行送出。
- **Rationale**: 符合組件圖「HTTP API ＋ 即時通知通道」的分工；HTTP 操作有明確的回應碼，方便測試與錯誤提示；
  單向推送讓 WebSocket 協定保持精簡。本機約 50 個連線時，`asyncio.gather` 並行送出遠低於 2 秒（SC-003）。
- **Alternatives considered**: Server-Sent Events（使用者已指定 WebSocket）；輪詢（無法保證 2 秒且浪費資源）；
  Socket.IO（多一個相依，記憶體內單一程序不需要）。

## R3. 斷線、離開與重新連線（spec Assumption 中「斷線過久」的門檻）

- **Decision**:
  - WebSocket 以 **1000 / 1001** 正常關閉（分頁關閉、重新整理、離開頁面）→ 立刻移除該連線，老師端成員數立即更新。
  - **異常中斷**（1006 等）→ 標記為「斷線中」，保留 **10 秒寬限期**；期間內以同一 token 重新連上即恢復，
    並立刻收到目前階段（FR-020）；逾時即移除。
  - 取得 token 後 **10 秒內**未建立 WebSocket 的連線同樣移除，避免殘留幽靈成員。
  - 伺服器不認得的 token 連線時，以關閉碼 **4401** 關閉，前端回到登入／加入畫面。
- **Rationale**: 瀏覽器在重新整理與關閉分頁時會送出 1001，因此正常情況不會殘留成員；
  只有網路異常才需要寬限期。10 秒足以涵蓋本機短暫中斷，又不會讓成員數長時間失準。
- **Alternatives considered**: 不設寬限期（短暫斷線就變成新成員，與 FR-020 衝突）；
  更長寬限期（重新整理後老師看到的人數長時間偏高）。

## R4. 並發的階段切換（FR-018）

- **Decision**: 後端以**單一 Uvicorn worker** 執行；`ActivityPhaseManager` 以 `AppState` 持有的 `asyncio.Lock`
  （與組別管理共用，見 R11）包住「檢查目前階段 → 檢查前置條件 → 轉換 → 廣播」。第二個要求在鎖內看到的是新階段，因而被拒絕並回傳目前階段。
- **Rationale**: 狀態只在記憶體中，多 worker 會各自擁有一份狀態；單 worker 加鎖即可保證只轉換一次。
- **Alternatives considered**: 樂觀鎖或版本號（單程序下不必要）；多 worker 加外部儲存（違反「不使用資料庫」）。

## R5. 可擴充的階段狀態機

- **Decision**: `ActivityPhase` 為 enum；合法轉換以**轉換表**表示，每筆包含「動作名稱、起始階段、目標階段、
  前置條件（guard）清單」。子功能 1 定義：
  - `open_answering`：準備中 → 搶答中，guard：題目數 > 0。
  - `end_answering`：搶答中 → 已結束，無 guard。
  - `publish_result`：已結束 → 結果已公布（轉換已定義，但 HTTP 端點由子功能 4 提供）。
  後續子功能可加入 guard（例如子功能 4 要求「每題都已確認」），不需修改既有程式。
  「結果已公布」沒有任何出邊，為終止階段（FR-013）。**[由 005 修訂](../005-export-and-restart/data-model.md)（D3）**：轉換表新增 `restart_from_ended`、`restart_from_published`，共 5 組轉換。
- **Rationale**: 符合類別圖 `ActivityPhase.canTransitionTo()` 與 `ActivityPhaseManager` 的分工，
  並滿足使用者「留意階段狀態機未來可能擴充」的要求。
- **Alternatives considered**: 以 if/else 寫死於各方法（新增 guard 需要改多處）；引入第三方狀態機套件（規模過小，不划算）。

## R6. 子功能 2 尚未完成時的題目數（FR-015）

- **Decision**: 定義 `QuestionCountProvider` 介面（類別圖已有）。子功能 1 提供預設實作
  `ZeroQuestionCountProvider`，永遠回傳 0。自動測試以 FastAPI 依賴覆寫注入假的題目數。
  人工驗證時可設定環境變數 `VIBE_DEV_QUESTION_COUNT=3`，改用固定數量的示範實作；
  子功能 2 完成後改由題庫提供，此環境變數即移除。
- **Rationale**: 讓「開啟搶答成功」與「未匯入題目被拒絕」兩種情境在子功能 2 之前都能驗證。
- **Alternatives considered**: 在子功能 1 先做簡易題目匯入（超出範圍）；只靠自動測試（違反原則 X 的人工驗證）。

## R7. 前端結構與畫面切換

- **Decision**: Vite + React + TypeScript，React Router 提供兩個入口：`/`（學生加入）與 `/teacher`（老師登入）。
  連線身分與目前階段存放在 `SessionProvider`（React Context，純記憶體）。
  `PhaseSyncClient`（組件圖中的「階段同步用戶端」）封裝 WebSocket 連線、認證、重連與訊息分派。
  開發時 Vite proxy 把 `/api` 與 `/ws` 轉給後端，前後端同源，不需設定 CORS。
- **Rationale**: 兩個入口對應兩種角色；同源 proxy 讓本機啟動最簡單（原則 IX）。
  依功能分資料夾（`features/`），子功能 2–5 各自新增資料夾即可。
- **Alternatives considered**: 純 JavaScript（型別可減少前後端訊息格式不一致）；Next.js（不需要伺服器端渲染）。

## R8. 錯誤回應格式

- **Decision**: 所有 HTTP 錯誤回傳 `{"error": {"code": "<機器可讀代碼>", "message": "<繁體中文提示>"}}`，
  前端直接顯示 `message`。代碼清單見 [contracts/http-api.md](./contracts/http-api.md)。
- **Rationale**: spec 多處要求「明確提示」，統一格式讓前端與測試都能以 `code` 判斷、以 `message` 顯示。
- **Alternatives considered**: FastAPI 預設 `{"detail": ...}`（422 驗證錯誤格式與其他錯誤不一致）。

## R9. 示範帳密（原則 VI）

- **Decision**: `T001 / T001` 定義在後端設定模組，旁邊註解「僅供本機示範使用」；README 與 quickstart 同樣註明。
  密碼比對使用 `secrets.compare_digest`。不提供 `.env`，若日後需要覆寫，`.env` 已列入 `.gitignore`。
- **Rationale**: constitution 明定示範帳密不屬機敏資料，但必須標示用途。

## R11. 組別移除／改名時踢回該組學生（FR-024）

- **Decision**:
  - `GroupRegistry.add_group` / `remove_group` / `rename_group` 與 `ActivityPhaseManager` 的階段切換（含開啟搶答）
    共用 **`AppState` 持有的同一把 `activity_lock`**，確保改名或移除進行中不會同時開啟搶答。
  - `GroupRegistry.remove_group` / `rename_group` 在 `準備中` 一律允許（不再檢查成員數），並在該鎖內依序：
    0. 由 `GroupRegistry` 檢查目前階段是否為 `準備中`，否則回 `PHASE_LOCKED`（API 層不另外檢查）；
    1. 更新組別清單；
    2. 呼叫 `SessionRegistry.remove_group_members(code)`，**立即**從註冊表移除該組所有成員（含 `PENDING`、`DISCONNECTED`），
       使其 token 失效；
    3. 呼叫 `PhaseBroadcaster.notify_kicked()`：對其中已連線者送出 `kicked` 訊息，接著以關閉碼 **4410** 關閉連線；
    4. 呼叫 `broadcast_group_counts()` 通知老師。
  - `kicked` 訊息內容：`reason`（`GROUP_REMOVED` / `GROUP_RENAMED`）、`newCode`（僅改名時）、`message`（繁體中文提示）。
  - 前端 `PhaseSyncClient` 收到 `kicked` 時把提示交給 `SessionProvider`；`SessionProvider` 清除記憶體中的身分，
    導回 `/` 加入畫面並顯示提示，**不**自動重連。若只收到 4410 而沒收到 `kicked`（例如訊息遺失），顯示通用提示
    「所屬組別已變更，請重新加入」。
  - 被踢回的 token 之後呼叫 HTTP 會得到 401 `UNAUTHENTICATED`；以 WebSocket 重連會得到 4401。
- **Rationale**: 先移除身分再通知，保證斷線中的成員稍後重連也無法恢復（spec Edge Cases「被踢回的成員」）；
  通知只送給該組成員，其他組別不會察覺（原則 II、FR-024）。與階段切換共用同一把鎖，避免「改名進行中開啟搶答」；清單更新與成員移除在第一次送出通知前同步完成，
  因此加入要求不會插在中間而加入已移除的組別。
- **Alternatives considered**:
  - 只發 `groups_updated` 讓學生自行判斷：學生端拿不到組別清單（資訊隔離），不可行。
  - 改名時自動把成員移到新代碼、不踢回：與使用者規則「需用新代碼重新加入」不符。
  - 只關閉連線、不送訊息：學生看不到原因，不符合「顯示提示」。

## R10. 測試策略

- **Decision**:
  - 後端 pytest：`tests/unit`（狀態機、組別比對、註冊表）、`tests/api`（HTTP 合約，`httpx` + `TestClient`）、
    `tests/ws`（WebSocket 合約與廣播，`TestClient.websocket_connect`）。
  - 前端 Vitest + Testing Library：畫面依階段顯示、錯誤訊息、`PhaseSyncClient` 以假的 WebSocket 測試重連、4401 處理，
    以及 `kicked` / 4410 踢回加入畫面並顯示提示（R11）；
    並以測試確認程式未使用 `localStorage`、`sessionStorage` 與 `document.cookie`。
  - 人工驗證：[quickstart.md](./quickstart.md) 的跨分頁步驟（原則 X）。
  - 圖表一致性：實作完成後逐項比對類別圖與時序圖（原則 VIII），列在 quickstart 的檢查表。
- **Rationale**: 自動測試涵蓋規則與合約，人工驗證涵蓋多分頁同步與畫面呈現。
