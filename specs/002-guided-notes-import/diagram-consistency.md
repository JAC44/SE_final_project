# 圖表與程式碼一致性檢查（constitution 原則 VIII）— 子功能 2

**日期**：2026-11-23｜**範圍**：`diagrams/sf2-class.puml`、`diagrams/sf2-sequence.puml`、`diagrams/system-component.puml`
**方法**：依 [quickstart.md](./quickstart.md) §5 逐項比對圖與 `backend/app/`、`frontend/src/`。圖與程式不一致時，實作都是依
自動測試驗證過的行為，因此**全部以更新 `.puml` 處理，沒有修改程式**；並以
`java -jar plantuml.jar diagrams/sf2-class.puml diagrams/sf2-sequence.puml diagrams/system-component.puml`
重新產生三張 PNG（無語法錯誤，已檢視輸出）。子功能 1 的圖與 PNG 沒有變動。

## 結果摘要

- 一致：`sf2-class.puml` 的所有類別都有對應程式；`QuestionBank` 實作 `QuestionCountProvider`，`AppState.question_count_provider`
  指向題庫，`VIBE_DEV_QUESTION_COUNT` 在程式、測試、README 中 0 筆；`sf2-sequence.puml` 的匯入順序與實作一致。
- 發現並處理 **21 項差異**，全部更新圖表：類別圖 C1–C10、時序圖 S1–S6、元件圖 K1–K5。

## 類別圖（`sf2-class.puml`）

| # | 差異 | 處理 | 位置 |
|---|------|------|------|
| C1 | `AppState` 另有 `question_count_provider`（指向 `question_bank`），圖上沒有 | 新增 `+questionCountProvider` | `state.py` |
| C2 | `FakeSheetsGateway` 另有 `email`、`failOnEditCheck`、`started`、`calls`，圖上只列 `failOnFetch／canEdit／raiseUnexpected／gate` | 補齊成員 | `tests/fakes/fake_sheets_gateway.py` |
| C3 | `ServiceAccountConfig` 有 `getCredentials()`（只給真實 gateway），`fromEnv` 接受 `env` 參數 | 新增方法、`fromEnv(env)` | `service_account.py` |
| C4 | `GoogleSheetsGateway` 另有 `serviceAccountEmail()`、`_build_services`、`_map_http_error` | 補上 | `google_sheets.py` |
| C5 | `GuidedNotesParser` 實作為模組函式 `parse()` 加內部 `_SheetParser`，方法是 `find_header`／`find_fallback`／`row_kind`／`_answer_cells`，另有公開的 `parse_number`、`classify_header`；圖上是 `detectLayout`／`findQuestionCells`／`questionRowRange`／`answerCellsIn` | 改為實際結構與名稱 | `guided_notes_parser.py` |
| C6 | 解析器註解少了：題號類在左作答類在右、同格兩類不採用、備援排除橫跨多欄的合併格與作答欄須在題號欄右側、題號格縱向合併範圍內的列一律屬於該題、縱向延續略過／被左側合併蓋過不算作答格 | 補進註解 | 同上 |
| C7 | `GuidedNotesImport` 有 `to_summary()`，圖上沒有 | 新增方法與關聯 | `question.py` |
| C8 | `ImportSummary` 的 `questions`／`layouts` 實際是 `QuestionSummary`／`LayoutSummary`（版面摘要用 1 起算列號與欄位字母，與 `SheetLayout` 不同），另有 `to_dict()` | 新增兩個類別與關聯，更新型別 | `question.py` |
| C9 | `GuidedNotesImportService` 另有 `gateway`、`key_problem`、唯讀 `import_in_progress`、`_require_preparing()` | 補上成員 | `guided_notes_import.py` |
| C10 | `ImportError` 沒有 `message`，實際有 `extra`（`serviceAccountEmail`、`setupHint`、`acceptableFormats`、`phase`）；訊息由 API 層 `import_error_to_app_error()` 依固定表產生 | 修正欄位並加註解（含 500 `INTERNAL_ERROR`） | `import_error.py`、`errors.py` |

類別圖其餘項目逐一核對一致：`SpreadsheetRef.parse`、`SpreadsheetSnapshot`、`SheetGrid`（`cell`／`merge_at`／`last_row`）、`GridRange`、
`SheetsGateway`（Protocol 三個方法）、`SheetLayout`、`ParseResult`、`Question`、`AnswerCell`、`QuestionBank`（五個方法）、
`ServiceAccountInfo`、`ImportErrorCode`（11 個值）、`PhaseBroadcaster.broadcast_questions_updated`，以及全部關聯與多重性
（`GuidedNotesImportService → AppState` 取得共用鎖、`..> ActivityPhaseManager` 以 `current_phase()` 確認準備中）。

## 時序圖（`sf2-sequence.puml`）

| # | 差異 | 處理 | 位置 |
|---|------|------|------|
| S1 | 第 1 段 `import-status` 回應實際是 `serviceAccount`（email、setupHint）＋ `current` ＋ `importInProgress` | 更新訊息文字 | `routers/questions.py` |
| S2 | 「複製」失敗或瀏覽器不支援剪貼簿時改為選取 email 文字，圖上沒有 | 補註於第 1 段 | `QuestionImportPanel.tsx` |
| S3 | 前端在階段非「準備中」或金鑰未設定時按鈕本來就停用（不只送出中停用） | 更新第 2 段第一步的說明 | `QuestionImportPanel.tsx` |
| S4 | 非預期例外：API 層回 500 `INTERNAL_ERROR`、日誌只記例外類型；`finally` 另涵蓋取消 | 新增註解並更新 `finally` 文字 | `routers/questions.py`、`guided_notes_import.py` |
| S5 | `NOT_A_SPREADSHEET` 另一個來源：Drive `files.get` 的 `mimeType` 不是 Google 試算表 | 於第 3 段加註 | `google_sheets.py` |
| S6 | 第 3 段是 `alt` 分支，沒有表達實際檢查順序 | 加註「IMPORT_IN_PROGRESS → PHASE_LOCKED（前置）→ KEY_NOT_CONFIGURED → INVALID_LINK → Google 讀取與權限 → 解析 → PHASE_LOCKED（取得鎖後）」 | `guided_notes_import.py` |

時序圖其餘部分核對一致：旗標檢查在第一個 `await` 之前設定 → 前置確認準備中 → 金鑰 → 連結 → `fetch_snapshot`（執行緒、不持鎖）→
`ensure_editable`（執行緒）→ `parse` → 取得 `activity_lock` 再確認 → `replace` → 釋放 → `broadcast_questions_updated` →
`finally` 解除旗標（自動測試 `test_import_in_progress_flag.py`、`test_import_vs_open_answering_race.py` 驗證順序與鎖）；
第 5 段開啟搶答經 `QuestionCountProvider` 查題數。

## 元件圖（`system-component.puml`）

| # | 差異 | 處理 | 位置 |
|---|------|------|------|
| K1 | 金鑰由 `ServiceAccountConfig` 在啟動時載入，圖上是 `Gateway → KeyFile` | 新增 `ServiceAccountConfig` 組件：`Gateway → SaConfig`、`SaConfig → KeyFile` | `service_account.py` |
| K2 | 匯入服務以 gateway 的 email 判斷金鑰是否已設定，圖上沒有這條相依 | 新增 `NotesReader → SaConfig` | `guided_notes_import.py` |
| K3 | 題目匯入畫面經 `SessionProvider` 取得並更新題號清單，圖上沒有 | 新增 `TImport ..> SessionProv` | `QuestionImportPanel.tsx` |
| K4 | 廣播器除階段變更外還推送 `questions_updated`（只送老師） | 更新 `Broadcaster → RtChannel` 標籤 | `broadcaster.py` |
| K5 | 子功能 2 註解仍寫「本次範圍」 | 改為「已完成」 | — |

元件圖其餘子功能 2 組件與相依方向一致：`HttpApi → NotesReader`、`NotesReader → Gateway／Detector／QBank`、`NotesReader ..> Phase`
（共用鎖內確認準備中）、`NotesReader → Broadcaster`、`Gateway → SheetsApi／DriveApi`、`QBank → Store`、`Phase ..> QBank`
（經 `QuestionCountProvider`）。

## 與 `quickstart.md` §5 清單對照

- [x] `sf2-class.puml` 每個類別都有對應程式，方法名稱一致（snake_case 對應）；差異 C1–C10 已更新圖。
- [x] `QuestionBank` 實作 `QuestionCountProvider`，`AppState.question_count_provider` 指向題庫；`VIBE_DEV_QUESTION_COUNT` 已完全移除（0 筆）。
- [x] `sf2-sequence.puml` 流程與實作順序一致（S1–S6 處理後）。
- [x] `system-component.puml` 子功能 2 的組件與相依方向一致（含 Google Sheets API、Google Drive API、本機金鑰檔；K1–K5 處理後）。

## 重新產生 PNG

```powershell
java -jar plantuml.jar diagrams/sf2-class.puml diagrams/sf2-sequence.puml diagrams/system-component.puml
```

三張 PNG 已更新（`sf2-class.png`、`sf2-sequence.png`、`system-component.png`）。
