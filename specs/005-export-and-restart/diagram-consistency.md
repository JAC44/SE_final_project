# 圖表與程式碼一致性驗證（T048，constitution 原則 VIII）

比對對象：`diagrams/sf5-class.puml`、`sf5-sequence.puml`、`system-component.puml`、`sf1-class.puml` 與 `backend/app`、`frontend/src`。

## 發現的差異與處理（階段 1、2 新增而 plan／圖沒列的項目）

| # | 差異 | 處理 |
|---|------|------|
| 1 | `ActivityPhaseManager.require_restartable()` 圖上沒有 | sf5-class、sf1-class 新增；sf5-sequence 與 system-component 的重新開始檢查改寫為 `requireRestartable()` |
| 2 | `verify_layout` 是 `services/writeback.py` 的**模組函式**，圖上畫成 `WritebackService.verifyLayout` 方法 | sf5-class 改為獨立的 `VerifyLayout`（模組函式），`WritebackService ..> VerifyLayout`、`VerifyLayout ..> GuidedNotesParser`；sf5-sequence 標註為模組函式 |
| 3 | `AppState.export_clock`（可注入時鐘）圖上沒有 | sf5-class 的 `AppState` 新增 `exportClock`；system-component 的 CsvExporter 標註 |
| 4 | `PlanOutcome`、`ReadError` 圖上沒有，`preparePlan()` 圖上回 `WritebackPlan` | sf5-class 新增兩個類別並改 `preparePlan(): PlanOutcome`；sf5-sequence 的回傳改為 PlanOutcome（含 ReadError） |
| 5 | `CsvExporter` 實為 `csv_export.py` 的模組純函式；圖上的 `export(): ExportFile` 與 `ExportFile` 類別不存在，持鎖取快照、記錄時間、推送由 `api/routers/export.py` 負責 | sf5-class 移除 `export()` 與 `ExportFile`，新增 `ExportRouter`，`CsvExporter` 改列實際的 `buildRows/guardFormula/toCsvBytes/filename/contentDisposition`；sf5-sequence 的持鎖、快照、推送改由 API 端點執行 |
| 6 | `ResultConfirmationService.export_snapshot()` 圖上沒有 | sf5-class 新增，並改由它連到 `SubmissionBook`、`QuestionBank` |
| 7 | `WritebackPlan` 缺 `questionCount`、`cellCount`、`lastWrittenAt` | sf5-class 補上 |
| 8 | `RestartService.restart()` 實際回傳 `PhaseChangeResult`（圖為 void）；檢查順序與推送順序需寫明 | sf5-class 修正回傳型別與註解順序 |
| 9 | `PhaseBroadcaster.broadcast_questions_cleared()` 在 sf1-class 沒有 | sf1-class 新增 |
| 10 | 老師 view 的 `export` 區塊改為「有紀錄時才出現」 | sf5-class 的 ViewProjector 註解已修訂（階段 3 開始前）；與 contracts、data-model 一致 |
| 11 | system-component 的 SF5 註解仍寫「規格階段」 | 改為「後端與前端已實作，人工驗證待執行」 |

## 逐項檢查（quickstart §4）

| 項目 | 結果 |
|------|------|
| 類別與方法名稱（`WritebackService.prepare_plan/execute`、`RestartService.restart`、`ActivityExportState`、`SheetsGateway.write_values`、csv_export 函式） | 一致（差異 1–9 已修正） |
| 寫回只在開始與結束持有 `activity_lock`，Google 連線期間不持鎖 | 一致（`writeback.py` 的 `execute()` 三段） |
| 重新開始的檢查順序、清除、保留、推送順序 | 一致：`require_restartable` → 匯入／寫回進行中 → 四個 `clear()` → `restart_transition` → `phase_changed` → `questions_updated(null)` → `view_updated`；不動 `group_registry`、`session_registry` |
| 錯誤代碼與 contracts/http-api.md | 一致（`RESULT_NOT_PUBLISHED`、`WRITEBACK_IN_PROGRESS`、`NOTHING_TO_WRITE`、`RESTART_NOT_ALLOWED`、`RESTART_BLOCKED`、`WRITEBACK_INTERNAL_ERROR` 與寫回結果代碼） |
| 轉換表與 sf1-class 備註（已結束、結果已公布 → 準備中） | 一致（5 組轉換） |
| 重新產生 PNG | 已以 `java -jar plantuml.jar "./diagrams/*.puml"` 重新產生；只有 sf1-class、sf5-class、sf5-sequence、system-component 的 PNG 有變動 |

## PNG 尺寸（單位 px，皆需小於 4096）

| 圖 | 寬 | 高 |
|----|----|----|
| sf1-class | 2475 | 2208 |
| sf5-class | 3745 | 4000 |
| sf5-sequence | 3866 | 3865 |
| system-component | 4000 | 1308 |

其餘圖（sf1-sequence、sf2-*、sf34-*）未改動，寬高也都小於 4096。

## 方框字元檢查

四張有變動的 PNG 皆已目視檢視（縮圖），中文與符號正常顯示，沒有方框字元（tofu）。限制：圖面縮小檢視，未逐字放大；若要更嚴謹，請在放大後再看一次 sf5-class 與 system-component。

## 仍有的已知差異（未改，說明原因）

- `WritebackErrorCode` 在圖上是 enum，程式實際以字串常數（及 `ImportErrorCode`）表示；作為概念圖保留。
- `sf5-class` 的 `ExportRouter` 位置排版較分散（左側），屬 PlantUML 自動排版，不影響內容。

## Phase 7 補記（T054：作答格定位修訂，由 005 修訂子功能 2）

- 更新：`diagrams/sf2-class.puml`（`SheetLayout.answerEndColumn`、`GuidedNotesParser` 的 `isSubLabel`／`answerRangeEnd`／`targetCol`、備註第 5 點）與 `diagrams/sf2-sequence.puml`（`answerCellsIn`）。
- sf5-class、sf5-sequence、system-component 不涉及作答格如何定位（只用「匯入時記錄的作答格位置」），不需修改；`diagrams` 中沒有任何 `G5`／`G6` 字面值。
- 重新產生 sf2-class、sf2-sequence 的 PNG：4000×1138、2735×4000（寬高皆 < 4096）；其餘圖的 PNG 沒有變動。sf2-class 已縮圖目視檢視，沒有方框字元（限制同上，未逐字放大）。

## Phase 8 補記（T062：CSV 答案欄 Excel 型別防護，由 005 修訂）

- 更新：`sf5-class.puml`（`CsvExporter` 新增 `guardAnswer`、`guardExcelText` 與備註）、`sf5-sequence.puml`（CSV 防注入步驟加入答案欄型別防護）、`system-component.puml`（CSV 匯出器註解）。
- 程式碼：`csv_export.py` 新增 `guard_excel_text`、`guard_answer`，`to_csv_bytes` 只對答案欄使用；`writeback.py` 未修改，寫回仍是 RAW。
- 重新產生 PNG：sf5-class 3949×4000、sf5-sequence 4046×3882、system-component 3999×1292（寬高皆 < 4096）；其餘圖未改動。未逐字放大檢視是否有方框字元，只有新增的中文備註行，字型與既有行相同。
