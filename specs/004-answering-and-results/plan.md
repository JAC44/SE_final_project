# Implementation Plan: 子功能 3＋4 — 搶答流程與結果確認

**Branch**: `004-answering-and-results` | **Date**: 2026-11-24 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/004-answering-and-results/spec.md`

## Summary

開啟搶答後，學生收到題目（題號、作答格數、各格純文字敘述），以組別為單位整題送出答案；伺服器在 `activity_lock` 內一次完成
「檢查階段 → 檢查題號 → 檢查本組是否已送出 → 驗證每格（非空、≤ 200 字素群）→ 指派序號與順位 → 寫入」，因此順位不重複、同組只成功一次、不留部分資料。
結束搶答時在同一把鎖內建立每題預設判定（rank 1 的組或「無人答對」）；老師在「已結束」改選或標記（後到者生效），公布後鎖定。
學生與老師看到的所有資料都由單一投影函式 `ViewProjector.project(session)` 依「角色 × 階段」產生，HTTP、WebSocket 推送與重新連線快照共用。
沿用子功能 1 的階段機（已有 `publish_result` 轉換）、WebSocket 通道與子功能 2 的題庫；不新增相依套件。

## Technical Context

**Language/Version**: Python 3.14（後端）、TypeScript（前端，Node 24）

**Primary Dependencies**: FastAPI（沿用）；React 19、Vite、React Router（沿用）。**不新增相依套件**：字素群計數後端以標準程式庫實作、前端用 `Intl.Segmenter`（research R4、R15）

**Storage**: 執行期記憶體（`AppState` 新增 `SubmissionBook`、`ResultDecisionBook`）；不使用 Cookie、localStorage、sessionStorage

**Testing**: pytest（anyio、`asyncio.gather` 並發測試、FastAPI TestClient 的 WebSocket）；Vitest ＋ Testing Library；人工驗證模板（quickstart §3）

**Target Platform**: 本機（Windows 開發環境，瀏覽器多分頁）

**Project Type**: Web 應用（`backend/` ＋ `frontend/`）

**Performance Goals**: 題目下發、送出結果、作答狀況與判定更新、公布結果都在 2 秒內到達（SC-001、SC-002、SC-007、SC-008）；示範規模 10 組、50 個分頁

**Constraints**:
- 提交順位只由伺服器決定，不讀用戶端時間（原則 III、FR-014）；
- 學生資料一律由伺服器投影，不靠前端隱藏（原則 II、FR-017～FR-019）；
- 答案與敘述只以純文字顯示（FR-005）；
- 階段機保持單向，「結果已公布」為終止（子功能 1 FR-013）；
- 子功能 1、2、2 補充既有測試全部通過（FR-033）。

**Scale/Scope**: 最多 200 題 × 約 10 組；每格答案 ≤ 200 字素群；新增 3 個 HTTP 端點、1 種 WebSocket 訊息（`view_updated`）、`snapshot` 新增 `view`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 原則 | 檢核 | 結果 |
|------|------|------|
| I. 核心功能完整性 | 老師：開啟／結束搶答、檢視作答狀況與結果、確認勝出組；學生：作答、以組別送出、結束後檢視結果。匯出留給子功能 5，本功能提供 `confirmed_results()` 交接（research R13） | ✅ |
| II. 公平性與資訊隔離 | 單一投影函式依角色 × 階段產生資料（R6）；只推送給受影響的連線（R7）；送出不可撤回；預設最早提交為候選勝出組；老師可改選或標記無人答對；每階段 × 每通道都有隔離測試（R14） | ✅ |
| III. 伺服器為時間權威 | 順位與序號在 `activity_lock` 內由伺服器指派，請求模型不接受時間欄位（R3） | ✅ |
| IV. 動態匯入匯出 | 題目與作答格數全部來自題庫，不寫死；答案以題內順序對應作答格，位置資訊保留給子功能 5 | ✅ |
| V. CSV 匯出 | 不適用（子功能 5）；確認結果含改選與「無人答對」，供匯出使用 | ✅ N/A |
| VI. 機敏資料保護 | 不新增金鑰或設定；投影不含試算表 ID 或憑證；`test_no_secrets_leak` 持續有效 | ✅ |
| VII. 技術棧 | React ＋ FastAPI，不新增相依套件 | ✅ |
| VIII. PlantUML 設計優先 | 以 `sf34-class`、`sf34-submit-sequence`、`sf34-result-sequence`、`system-component` 為藍圖；本階段依 research 調整並重新產生 PNG；quickstart §4 列出實作後一致性檢查 | ✅ |
| IX. 本機模擬 | 不變 | ✅ |
| X. 人工與自動驗證 | pytest ＋ Vitest；quickstart §3 人工驗證模板 H1–H16（由人填寫） | ✅ |
| XI. 子功能拆分 | 子功能 3、4 合併為一個 feature（理由見 `docs/feature-breakdown.md`），有自己的 spec／plan／tasks；相依記載於 spec Dependencies | ✅ |

**Post-design re-check**（Phase 1 完成後）：設計未讓學生取得他組資訊或任何順位（直到公布）、未新增相依套件、未改變階段轉換規則；全部通過。

## Key Decisions（摘要，詳見 research.md）

| 主題 | 決定 | research |
|------|------|----------|
| 鎖 | 沿用 `activity_lock`，不另設提交鎖：送出必須與「結束搶答」互斥，第二把鎖只會帶來取得順序與死結風險 | R1 |
| 不可分割的送出 | 一次 `async with activity_lock`：階段 → 題號 → 已送出 → 格數 → 每格驗證 → 序號與順位 → 單一指派寫入 → 推送 | R2 |
| 順位 | 全域單調遞增 `received_seq`；`rank = 該題已接受數 + 1`；忽略用戶端時間 | R3 |
| 字數 | 簡化 UAX #29 擴充字素群（標準程式庫），前端 `Intl.Segmenter` 只做提示；共用測試案例含組合型表情 | R4 |
| 正規化 | 換行統一為 `\n` 後 `strip()`（含全形空白），不做 NFKC | R5 |
| 資訊隔離 | `ViewProjector.project(session)` 白名單投影；HTTP、WS 推送、重連快照共用 | R6 |
| 推送對象 | 送出只推送給該組與老師；判定只推送給老師；階段變更推送給全部 | R7 |
| 判定 | 每題一筆；後到者生效；公布讀當下最新並鎖定 | R8 |
| 階段機 | 沿用轉換表；`_transition` 新增轉換後掛鉤（進入已結束 → 預設判定；進入結果已公布 → 鎖定） | R9 |
| 推送時機 | 在鎖內推送完整 view，保證順序 | R10 |

## Design Blueprint（依 diagrams/）

| 圖中元素 | 實作位置 | 本次變更 |
|----------|----------|----------|
| `Answer`、`Submission`、`DecisionKind`、`ResultDecision`、`ConfirmedResult`、`MAX_ANSWER_LENGTH` | `backend/app/domain/answer.py` | 新增 |
| `count_graphemes()` | `backend/app/domain/text_length.py` | 新增（純函式） |
| `SubmissionBook`（含 `RankingService.assign` 的序號與順位） | `backend/app/services/submission_book.py` | 新增 |
| `SubmissionService.submit()`、`SubmitErrorCode` | `backend/app/services/submission_service.py` | 新增 |
| `ResultDecisionBook`、`ResultConfirmationService` | `backend/app/services/result_confirmation.py` | 新增 |
| `ViewProjector.project()` | `backend/app/services/view_projector.py` | 新增（唯一投影來源） |
| `AnswerBroadcaster.pushViews()` | `backend/app/services/broadcaster.py` | 新增類別（沿用 `PhaseBroadcaster` 的連線清單與 `_send`） |
| `ActivityPhaseManager._transition` | `backend/app/services/phase_manager.py` | 修改：轉換後掛鉤（R9）、推送 `view_updated` |
| `AppState` | `backend/app/state.py` | 修改：新增上述物件 |
| HTTP | `backend/app/api/routers/answers.py`、`results.py`、`view.py`；`activity.py` 新增 `publish-result` | 新增／修改 |
| `require_student`、錯誤表 | `backend/app/deps.py`、`backend/app/errors.py` | 修改 |
| WebSocket `snapshot.view` | `backend/app/api/ws.py` | 修改 |
| 學生活動畫面（題目與作答／老師確認中／結果） | `frontend/src/features/student-activity/` | 修改＋新增元件 |
| 老師作答狀況與結果確認畫面 | `frontend/src/features/answer-board/` | 新增 |

### 圖表調整（Phase 1 已完成並重新產生 PNG）

- `sf34-class.puml`：
  - `StudentViewBuilder` 改為 `ViewProjector`（學生與老師共用的唯一投影）；
  - `AnswerBroadcaster` 改為以 `pushViews(targets)` 推送完整 view，並列出推送對象；
  - `SubmitErrorCode` 與 contracts 對齊（`ANSWERING_NOT_OPEN`、`STUDENT_ONLY` 等），新增 `DecisionErrorCode`；
  - `Answer` 備註加入字素群計數（`count_graphemes`）；`SubmissionBook` 標明 `nextSeq` 與鎖內呼叫；
  - 新增 `TextLength`、`SubmitRejection`；`ActivityPhaseManager` 備註轉換後掛鉤；
  - 加上 `scale max 4000 width`（原圖超過 PlantUML 4096 px 上限被裁切），`≤` 改寫為「不超過」（字型無此符號）。
- `sf34-submit-sequence.puml`：送出檢查順序改為 R2 的順序；推送改為 `view_updated`（送出組與老師）。
- `sf34-result-sequence.puml`：結束搶答與公布在轉換掛鉤中建立預設判定與鎖定；重新整理改由 `ViewProjector` 產生。
- `system-component.puml`：`StudentViewBuilder` 改名為 `ViewProjector`，HTTP 與即時通道都經由它。

## Project Structure

### Documentation (this feature)

```text
specs/004-answering-and-results/
├── spec.md
├── plan.md              # 本檔
├── research.md          # R1–R15
├── data-model.md
├── quickstart.md        # 自動測試、人工驗證模板 H1–H16、圖表一致性檢查
├── contracts/
│   ├── http-api.md          # /api/view、/api/answers、/api/results/decisions、publish-result、字數案例
│   ├── websocket.md         # snapshot.view、view_updated
│   └── view-projection.md   # 角色 × 階段的投影內容與推送對象
├── checklists/requirements.md
├── tasks.md             # /speckit-tasks 產生
│   # 以下由 implement 階段建立
├── regression-baseline.md   # 既有測試數量基準與回歸結果
├── manual-verification.md   # H1–H16 模板，由人填寫
└── diagram-consistency.md   # 圖表與程式碼一致性
```

### Source Code (repository root)

```text
backend/
├── app/
│   ├── domain/
│   │   ├── answer.py                 # 新增：Answer、Submission、DecisionKind、ResultDecision、ConfirmedResult
│   │   └── text_length.py            # 新增：count_graphemes
│   ├── services/
│   │   ├── submission_book.py        # 新增
│   │   ├── submission_service.py     # 新增
│   │   ├── result_confirmation.py    # 新增：ResultDecisionBook、ResultConfirmationService
│   │   ├── view_projector.py         # 新增：唯一投影
│   │   ├── broadcaster.py            # 修改：AnswerBroadcaster
│   │   └── phase_manager.py          # 修改：轉換後掛鉤
│   ├── api/
│   │   ├── routers/answers.py        # 新增：POST /api/answers
│   │   ├── routers/results.py        # 新增：POST /api/results/decisions
│   │   ├── routers/view.py           # 新增：GET /api/view
│   │   ├── routers/activity.py       # 修改：publish-result
│   │   ├── schemas.py                # 修改：請求／回應模型
│   │   └── ws.py                     # 修改：snapshot.view
│   ├── deps.py                       # 修改：require_student
│   ├── errors.py                     # 修改：新增錯誤代碼
│   ├── state.py                      # 修改
│   └── main.py                       # 修改：掛載新 router
└── tests/
    ├── fixtures/grapheme_cases.json  # 新增：前後端共用的字數案例
    ├── unit/
    │   ├── test_text_length.py
    │   ├── test_answer_domain.py
    │   ├── test_submission_service.py
    │   ├── test_submission_concurrency.py
    │   ├── test_result_decisions.py
    │   └── test_view_projector.py
    ├── api/
    │   ├── test_answers_api.py
    │   ├── test_results_api.py
    │   ├── test_view_isolation_http.py
    │   ├── test_refresh_consistency.py
    │   └── test_activity.py              # 由 004 修訂（E1，見 tasks.md 修訂清單）
    └── ws/
        ├── test_question_release.py
        ├── test_submission_push.py
        ├── test_teacher_board.py
        ├── test_result_push.py
        ├── test_view_isolation_ws.py
        ├── test_view_isolation_reconnect.py
        └── test_student_channel.py、test_ws_channel.py、test_questions_updated.py、test_phase_broadcast.py
                                          # 由 004 修訂（E2–E5）

frontend/src/
├── api/types.ts                                   # 修改：View 型別、snapshot.view、view_updated
├── session/SessionProvider.tsx                    # 修改：view 狀態
├── sync/PhaseSyncClient.ts                        # 修改：view_updated
├── shared/
│   ├── components/PlainText.tsx                   # 新增
│   ├── components/QuestionCellDescription.tsx     # 新增
│   ├── components/PublishedResults.tsx            # 新增（學生與老師共用）
│   └── text/graphemeLength.ts                     # 新增：Intl.Segmenter
├── features/student-activity/
│   ├── StudentActivityPage.tsx                    # 修改：依 view 切換
│   ├── AnsweringView.tsx                          # 新增：題目清單、整題作答表單、本組已送出
│   └── AwaitingConfirmation.tsx                   # 新增：老師確認中
├── features/answer-board/
│   ├── AnswerBoard.tsx                            # 新增：每題 × 每組
│   └── ResultConfirmationPanel.tsx                # 新增：判定、確認對話框、公布結果
└── features/teacher-console/TeacherConsole.tsx    # 修改：放入 AnswerBoard 與確認面板
# 另：shared/components/QuestionCellDescription.tsx（自 QuestionImportPanel 抽出，DOM 不變）
# 測試：各元件同目錄的 *.test.tsx；graphemeLength.test.ts（讀後端同一份字數案例）；
#       sync/viewSync.test.ts；answer-board/noUnsafeHtmlAnswering.test.ts（新檔，不改子功能 2 補充的 noUnsafeHtml.test.ts）
```

**Structure Decision**：沿用子功能 1、2 的 `backend/` ＋ `frontend/` 結構；後端依「領域 → 服務 → API」分層新增模組，前端以 feature 目錄區分學生與老師畫面，共用元件放 `shared/`。

## Complexity Tracking

無違反 constitution 的設計，不需填寫。
