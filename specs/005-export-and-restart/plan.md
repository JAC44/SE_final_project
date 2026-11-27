# Implementation Plan: 子功能 5 — 結果匯出與重新開始

**Branch**: `005-export-and-restart` | **Date**: 2026-11-25 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/005-export-and-restart/spec.md`

## Summary

「結果已公布」後，老師可匯出 CSV（長格式、UTF-8 BOM、防公式注入、中文檔名＋英數備援）與把勝出答案寫回原 Google 試算表。
寫回沿用子功能 2 的模式：只在開始與結束短暫持有 `activity_lock`，與 Google 連線期間不持鎖，以「寫回進行中」旗標確保同時只有一個；
寫入前重讀並以匯入規則重新辨識比對版面，再以 `values.batchUpdate`（RAW）一次寫入全部勝出答案；結果不明時重讀比對並列出已寫入／未寫入。
「已結束」或「結果已公布」時老師可重新開始：在一次持鎖中清除題目與匯入來源、作答與順位、判定與標記、匯出紀錄並回到「準備中」；
組別、老師登入、學生身分與 token 都保留，學生收到準備中的 view。全部沿用 `ViewProjector` 與 WebSocket，不新增相依套件。

## Technical Context

**Language/Version**: Python 3.14（後端）、TypeScript（前端，Node 24）；Java 只用於產生 PlantUML 圖

**Primary Dependencies**: FastAPI、google-api-python-client／google-auth（沿用）；React 19、Vite、React Router（沿用）。不新增套件（CSV 用 Python 標準 `csv`）

**Storage**: 執行期記憶體（`AppState` 新增 `export_state`）；不使用 Cookie、localStorage

**Testing**: pytest（anyio、`FakeSheetsGateway` 擴充寫入與失敗模式，不連網）；Vitest ＋ Testing Library；真實 Google 試算表人工驗證模板（quickstart §3）

**Target Platform**: 本機（Windows 開發環境、瀏覽器多分頁）；寫回連到真實 Google 試算表

**Project Type**: Web 應用（`backend/` ＋ `frontend/`）

**Performance Goals**: 100 題內確認寫回到顯示完成 15 秒內；CSV 3 秒內下載；重新開始與寫回結果 2 秒內同步到所有分頁（SC-006、SC-007、FR-019）

**Constraints**:
- 不寫死儲存格：只用匯入時記錄的作答格位置，寫入前重新辨識比對（原則 IV）；
- 寫回以 RAW 純文字；CSV 防注入只在 CSV 路徑（research R2、R6）；
- 金鑰不得出現在程式碼、文件、日誌、錯誤訊息（原則 VI）；授權範圍不變（`SCOPES` 已含 `spreadsheets`）；
- 子功能 1～4 既有測試除 research R11 的 T1、T2 外一行不改且全部通過。

**Scale/Scope**: 最多 200 題 × 約 10 組；新增 5 個 HTTP 端點、0 種新 WebSocket 訊息（沿用 `view_updated`，`questions_updated` 允許 `summary: null`）

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 原則 | 檢核 | 結果 |
|------|------|------|
| I. 核心功能完整性 | 補齊「將確認後的勝出答案匯出並寫回原 Guided Notes 對應的填空格」；學生結束後看結果沿用 3＋4 | ✅ |
| II. 公平性與資訊隔離 | 匯出、寫回、寫回狀態只給老師；學生 view 不含 `export` 區塊（鍵名掃描測試）；重新開始後學生看不到上一場資料；階段同步沿用 | ✅ |
| III. 伺服器為時間權威 | CSV 的順位直接取自伺服器指派的 rank；匯出時間與檔名時間為伺服器時間 | ✅ |
| IV. 動態匯入匯出 | 寫回只依匯入時記錄的作答格；寫入前以匯入規則重新辨識比對，三份範本測試；格數不符即拒絕而非靜默略過 | ✅ |
| V. CSV 匯出 | 含改選與「無人答對」的確認結果；UTF-8 BOM；防公式注入 | ✅ |
| VI. 機敏資料保護 | 沿用服務帳戶，不新增金鑰或範圍；錯誤訊息固定文字；`test_no_secrets_leak` 擴及新端點 | ✅ |
| VII. 技術棧 | React ＋ FastAPI；Java 只用於 PlantUML；不新增套件 | ✅ |
| VIII. PlantUML 設計優先 | 以 `sf5-class`、`sf5-sequence`、`system-component`、`sf1-class` 為藍圖；本階段補上寫回短暫持鎖並重新產圖；quickstart §4 為實作後一致性檢查 | ✅ |
| IX. 本機模擬 | 不變 | ✅ |
| X. 人工與自動驗證 | pytest ＋ Vitest；quickstart §3 人工驗證模板 M1–M16（需複製測試用試算表，由人填寫） | ✅ |
| XI. 子功能拆分 | 本功能有自己的 spec／plan／tasks；對子功能 1、2、3＋4 文件的修訂列在 research R11 | ✅ |

**Post-design re-check**：設計未讓學生取得匯出或寫回資訊、未新增套件或授權範圍、未寫死儲存格；全部通過。

## Key Decisions（摘要，詳見 research.md）

| 主題 | 決定 | research |
|------|------|----------|
| 鎖 | 沿用 `activity_lock`；寫回開始與結束短暫持鎖，Google 期間不持鎖；`writeback_in_progress` 在鎖內設定與清除 | R1 |
| 寫入 | `SheetsGateway.write_values` → `values.batchUpdate`、`RAW`、`'工作表'!A1` | R2 |
| 結果不明 | 連線類例外 → 重讀比對 → `INTERRUPTED` ＋ 已寫入／未確認清單；不自動還原 | R3 |
| 版面比對 | 重新辨識後比對工作表、題號與題號格、作答格數量與位置 | R4 |
| 測試替身 | `FakeSheetsGateway` 可變狀態、批次原子性、失敗模式、版面變更輔助 | R5 |
| CSV | 標準 `csv`、QUOTE_MINIMAL、CRLF、BOM；`guard_formula` 只在 CSV 路徑；答案欄另有 Excel 型別防護 `guard_answer`（[由 005 修訂](./contracts/csv-format.md)，人工驗證發現 `1/2`、`001` 被 Excel 轉型，Phase 8） | R6 |
| 檔名 | `filename`（英數）＋ `filename*`（UTF-8 中文）；前端 fetch ＋ Blob 下載 | R7 |
| 重新開始 | 新增兩條轉換；一次持鎖：檢查 → 清除 → 轉換 → 推送；組別與身分不動 | R8 |
| 錯誤 | 開始前拒絕用 HTTP 409；寫回開始後一律 200 ＋ `WritebackResult` | R9 |
| 推送 | 老師 view 新增 `export` 區塊；重新開始送 `phase_changed`、`questions_updated(null)`、`view_updated` | R10 |
| 修訂清單 | 6 處既有文件（D1–D6）、2 個既有測試（T1、T2） | R11 |

## 對既有規定與既有測試的修訂（research R11）

| # | 類型 | 位置 | 修訂 |
|---|------|------|------|
| D1 | 規格 | `specs/001-login-group-phase-sync/spec.md` Clarifications（重新開始）、FR-013、Assumptions | 標註「由 005 修訂」：已結束與結果已公布可重新開始回到準備中 |
| D2 | 資料模型 | `specs/001-login-group-phase-sync/data-model.md` 階段表 | 標註「由 005 修訂」 |
| D3 | 研究 | `specs/001-login-group-phase-sync/research.md` 轉換表段落 | 標註「由 005 修訂」 |
| D4 | 規格 | `specs/004-answering-and-results/spec.md` Edge Cases「公布後」 | 標註「由 005 修訂」 |
| D5 | 計畫／研究／資料模型 | `specs/004-answering-and-results/plan.md` Constraints、`research.md` R9、`data-model.md` 狀態圖 | 標註「由 005 修訂」 |
| D6 | 契約 | `specs/002-guided-notes-import/contracts/websocket.md` `questions_updated` | 標註「由 005 修訂」：重新開始時 `summary: null` |
| T1 | 測試 | `backend/tests/unit/test_phase.py::test_only_three_transitions` | 改為 `test_transition_table`：恰為 5 條轉換（完全相等） |
| T2 | 測試 | `backend/tests/unit/test_phase.py::test_result_published_is_terminal` | 改為 `test_result_published_only_restarts_to_preparing`：唯一出邊為準備中；另斷言準備中、搶答中不能回到準備中 |

標註格式沿用子功能 2 補充：`[由 005 修訂](../005-export-and-restart/spec.md)` ＋ 一句說明；測試中加註 `# 由 005 修訂：<原因>`。

### 後續修訂（人工驗證 M5 發現，tasks T049–T056）

題組範本的作答標題 `G4:H4` 合併、題 1、2 每列是「G 欄小題標號＋H 欄空白格」，原解析器把 G 欄當作答格，寫回會覆蓋標號。依 [contracts/changes-to-002.md](./contracts/changes-to-002.md) 修訂子功能 2 的作答格定位（作答欄範圍＋小題標號規則），標註於 002 spec FR-012 等處與 003、005 的相關文件；既有測試只改題組範本題 1、2 的位置斷言（`G5/G6/G8/G9` → `H5/H6/H8/H9`，加註 `# 由 005 修訂`）。`WritebackService`、`verify_layout`、CSV、`ViewProjector` 不用改。

## Design Blueprint（依 diagrams/）

| 圖中元素 | 實作位置 | 本次變更 |
|----------|----------|----------|
| `TRANSITIONS` 新增 `restart_from_ended`、`restart_from_published` | `backend/app/domain/phase.py` | 修改 |
| `ExportRow`、`CellWrite`、`WritebackCell`、`WritebackPlan`、`LayoutMismatch`、`WritebackStatus`、`WritebackResult`、`WriteOutcomeUnknown` | `backend/app/domain/export.py` | 新增 |
| `ActivityExportState` | `backend/app/services/export_state.py` | 新增 |
| `CsvExporter`（`build_rows`、`guard_formula`、`to_csv_bytes`、檔名） | `backend/app/services/csv_export.py` | 新增 |
| `WritebackService`（`prepare_plan`、`execute`、`verify_layout`） | `backend/app/services/writeback.py` | 新增 |
| `RestartService.restart` | `backend/app/services/restart.py` | 新增 |
| `QuestionBank.clear`、`SubmissionBook.clear`、`ResultDecisionBook.clear` | 既有檔案 | 修改 |
| `SheetsGateway.write_values` | `backend/app/integrations/sheets_gateway.py`、`google_sheets.py` | 修改 |
| `FakeSheetsGateway` 寫入與失敗模式 | `backend/tests/fakes/fake_sheets_gateway.py` | 修改 |
| `ViewProjector` 老師 `export` 區塊 | `backend/app/services/view_projector.py` | 修改 |
| `PhaseBroadcaster.broadcast_questions_cleared` | `backend/app/services/broadcaster.py` | 修改 |
| HTTP | `backend/app/api/routers/export.py`（CSV、寫回計畫、寫回、狀態）、`activity.py`（restart） | 新增／修改 |
| 錯誤代碼 | `backend/app/errors.py` | 修改 |
| 老師「匯出、寫回與重新開始」畫面 | `frontend/src/features/results-export/` | 新增 |
| `questions_updated` 允許 `null` | `frontend/src/sync/PhaseSyncClient.ts`、`api/types.ts` | 修改 |

### 圖表調整（Phase 1 已完成並重新產生 PNG）

- `sf5-class.puml`：`ActivityExportState.writebackInProgress` 註明只在持鎖時設定；`WritebackService` 備註改為三段（開始持鎖 → Google 不持鎖 → 結束持鎖）；
  `SheetsGateway.writeValues` 回傳改為 `void`、新增 `WriteOutcomeUnknown`；`CsvExporter` 新增 `filename()`；`ViewProjector` 與 `PhaseBroadcaster.broadcastQuestionsCleared` 加入；錯誤代碼對齊 contracts。
- `sf5-sequence.puml`：寫回段補上「取得 activityLock → 建立計畫、設旗標 → 釋放」與「結束時取得鎖記錄結果、清旗標、推送」；結果不明時重讀比對；重新開始推送順序。
- `system-component.puml`：寫回服務標註短暫持鎖。
- `sf5-class.puml` 改用 `scale max 4000*4000`：加入新類別後高度超過 PlantUML 4096 px 上限（底部被裁切），改為同時限制寬與高。

## Project Structure

### Documentation (this feature)

```text
specs/005-export-and-restart/
├── spec.md
├── plan.md                     # 本檔
├── research.md                 # R1–R12
├── data-model.md
├── quickstart.md               # 自動測試、人工驗證模板 M1–M16、圖表一致性檢查
├── contracts/
│   ├── http-api.md             # 5 個端點、錯誤代碼與訊息
│   ├── websocket.md            # 老師 export 區塊、重新開始推送
│   ├── csv-format.md           # 欄位、範例、防注入測試案例
│   └── sheets-gateway-write.md # write_values 與 FakeSheetsGateway
├── checklists/requirements.md
├── tasks.md                    # /speckit-tasks 產生
│   # 以下由 implement 階段建立
├── regression-baseline.md
├── manual-verification.md
└── diagram-consistency.md
```

### Source Code (repository root)

```text
backend/
├── app/
│   ├── domain/
│   │   ├── phase.py                 # 修改：重新開始兩條轉換
│   │   └── export.py                # 新增
│   ├── services/
│   │   ├── export_state.py          # 新增
│   │   ├── csv_export.py            # 新增：純函式
│   │   ├── writeback.py             # 新增
│   │   ├── restart.py               # 新增
│   │   ├── question_bank.py         # 修改：clear()
│   │   ├── submission_book.py       # 修改：clear()
│   │   ├── result_confirmation.py   # 修改：ResultDecisionBook.clear()
│   │   ├── view_projector.py        # 修改：老師 export 區塊
│   │   └── broadcaster.py           # 修改：broadcast_questions_cleared()
│   ├── integrations/
│   │   ├── sheets_gateway.py        # 修改：write_values
│   │   └── google_sheets.py         # 修改：write_values（batchUpdate、RAW）
│   ├── api/routers/export.py        # 新增
│   ├── api/routers/activity.py      # 修改：restart
│   ├── errors.py                    # 修改
│   ├── state.py                     # 修改：export_state、writeback_service、restart_service
│   └── main.py                      # 修改：掛載 router
└── tests/
    ├── fakes/fake_sheets_gateway.py # 修改：寫入、失敗模式、版面變更
    ├── unit/
    │   ├── test_service_account_scopes.py   # 授權範圍含 spreadsheets 讀寫、不是 readonly
    │   ├── test_clear_and_export_state.py   # clear() 與 ActivityExportState、domain/export.py
    │   ├── test_csv_export.py               # 欄位、排序、無人答對、BOM、引號、防注入（csv-format.md 全部案例）、檔名
    │   ├── test_fake_sheets_gateway_write.py
    │   ├── test_google_sheets_write.py      # batchUpdate、RAW、錯誤對應、WriteOutcomeUnknown
    │   ├── test_writeback_layout.py         # 版面比對各項不符原因
    │   ├── test_writeback_service.py        # 計畫、成功、各種失敗、中斷後重讀、冪等、RAW 不加單引號
    │   ├── test_writeback_locking.py        # Google 期間不持鎖、旗標、同時寫回、與重新開始互斥
    │   ├── test_restart_service.py          # 階段限制、清除與保留、原子性、並發只一次
    │   └── test_phase.py                    # 由 005 修訂（T1、T2）
    ├── api/
    │   ├── test_export_api.py               # CSV 端點、標頭與檔名、權限與階段
    │   ├── test_writeback_api.py            # 含學生在各階段各通道都拿不到 export 區塊
    │   ├── test_restart_api.py
    │   └── test_export_formats.py           # 單題版、格式變化版
    └── ws/
        ├── test_restart_push.py             # 學生收到準備中 view、不被踢、token 有效；老師 questions_updated(null)
        └── test_writeback_push.py

frontend/src/
├── api/types.ts                                 # 修改：export 區塊、WritebackPlan/Result、questions_updated summary 可為 null
├── api/http.ts                                  # 修改：downloadCsv、getWritebackPlan、postWriteback、postRestart
├── sync/PhaseSyncClient.ts                      # 修改：summary null
├── sync/questionsCleared.test.ts                 # 新增（不修改既有 PhaseSyncClient.test.ts）
├── features/student-activity/StudentAfterRestart.test.tsx  # 新增
├── features/results-export/
│   ├── ResultsExportPanel.tsx                   # 新增：組合下列元件
│   ├── ExportCsvButton.tsx                      # 新增：fetch ＋ Blob 下載
│   ├── WritebackPanel.tsx、WritebackPlanDialog.tsx  # 新增：計畫確認 → 進行中 → 結果
│   ├── RestartButton.tsx                        # 新增：確認提示
│   ├── downloadFilename.ts                      # 新增：解析 Content-Disposition（filename* 優先）
│   └── *.test.tsx / *.test.ts、noUnsafeHtmlExport.test.ts
└── features/teacher-console/TeacherConsole.tsx  # 修改：已結束與結果已公布時顯示面板
```

**Structure Decision**：沿用 `backend/` ＋ `frontend/`；後端依「領域 → 服務 → API」新增模組，CSV 與寫回分成兩個獨立服務以分開測試；前端以新 feature 目錄放老師的匯出面板，不修改既有 `PhaseControls`。

## Complexity Tracking

無違反 constitution 的設計，不需填寫。
