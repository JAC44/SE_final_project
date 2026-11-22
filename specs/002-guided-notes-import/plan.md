# Implementation Plan: 子功能 2 — 老師匯入 Guided Notes 題目（直接串接 Google Sheets）

**Branch**: `002-guided-notes-import` | **Date**: 2026-11-23 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-guided-notes-import/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

老師在「準備中」貼上 Google 試算表連結或 ID，後端以服務帳戶讀取線上試算表（Sheets API v4 取值與合併範圍，Drive API 確認編輯權限），
由純函式 `GuidedNotesParser` 依表頭文字與表單結構辨識題號與作答格（支援題組、縱向合併、分隔列、表頭備援），全部成功才整批取代題庫，
並推送給所有老師分頁。`QuestionBank` 實作子功能 1 的 `QuestionCountProvider`，取代開發用的 `VIBE_DEV_QUESTION_COUNT`。

讀取期間不持鎖；最後「確認準備中＋取代題庫」在 `AppState.activity_lock` 內完成，與開啟搶答互斥。同一時間只允許一個匯入，
「匯入進行中」旗標在 `finally` 中解除。自動測試全部使用讀取 `samples/*.xlsx` 的假版 `SheetsGateway`，不連網、不需金鑰。

## Technical Context

**Language/Version**: Python 3.12+（開發機 3.14）；TypeScript，Node.js 20+（沿用子功能 1）

**Primary Dependencies**: 沿用 FastAPI、Uvicorn、Pydantic v2、React、React Router、Vite；
新增後端 `google-api-python-client`、`google-auth`、`google-auth-httplib2`（使用者指定）；後端 dev 新增 `openpyxl`（只供假版讀範本）

**Storage**: 後端記憶體（`AppState.question_bank`）；重啟即清空

**Testing**: 後端 pytest（anyio）＋ `FakeSheetsGateway`；前端 Vitest＋Testing Library；真實 Google 試算表以人工驗證（[quickstart.md](./quickstart.md) §4）

**Target Platform**: 本機（Windows 開發機）；需能連到 `sheets.googleapis.com`、`www.googleapis.com`

**Project Type**: Web application（沿用 `backend/`、`frontend/`）

**Performance Goals**: 100 題以內，送出到顯示題號清單 ≤ 10 秒（SC-003）；其他老師分頁 2 秒內更新（FR-020）；
匯入讀取期間 WebSocket 與其他 API 不受阻塞

**Constraints**: 不寫死任何儲存格／列／欄／工作表名稱（原則 IV）；金鑰不得出現在程式、文件、日誌、錯誤訊息（原則 VI）；
匯入全有或全無；同時只有一個匯入；學生端不得收到題目資訊（原則 II）；Google 用戶端為同步程式庫，須在執行緒中呼叫

**Scale/Scope**: 單份試算表 ≤ 200 題、多工作表；新增 2 個 HTTP 端點、1 種 WebSocket 訊息、1 個前端面板

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 原則 | 檢核 | 結果 |
|------|------|------|
| I. 核心功能完整性 | 完成老師「匯入 Guided Notes 題目」；保存每個作答格位置與試算表 ID，供子功能 5「寫回原 Guided Notes 填空格」 | ✅ |
| II. 公平性與資訊隔離 | `questions_updated` 只送老師；學生 API／snapshot 不含題目；匯入只能在準備中，且與開啟搶答互斥 | ✅ |
| III. 伺服器為時間權威 | `imported_at` 取伺服器時間；本子功能不涉及提交順位 | ✅ |
| IV. 動態匯入匯出 | 解析器只依表頭文字與結構（research R8、R9），以兩份範本＋欄位與表頭不同的表單＋無表頭表單測試；題數＝題號數 | ✅ |
| V. CSV 匯出 | 不適用（子功能 5） | ✅ N/A |
| VI. 機敏資料保護 | 金鑰路徑由 `GOOGLE_APPLICATION_CREDENTIALS` 指定、放 repo 外；`.gitignore` 新增金鑰檔樣式；回應／日誌不含金鑰並有自動測試；範本無個資 | ✅ |
| VII. 技術棧 | React + FastAPI；Google 官方 Python 套件屬後端相依；Java 仍只用於 PlantUML | ✅ |
| VIII. PlantUML 設計優先 | 以 `system-component`、`sf2-class`、`sf2-sequence` 為藍圖；Phase 1 補充細節並重新產生 PNG；quickstart §5 列出實作後一致性檢查 | ✅ |
| IX. 本機模擬 | 系統仍只在本機執行；Google Sheets 為外部資料來源，不需架設對外伺服器 | ✅ |
| X. 人工與自動驗證 | pytest（假版 gateway）＋ Vitest，加上真實 Google 試算表 13 步人工驗證 | ✅ |
| XI. 子功能拆分 | 子功能 2 擁有自己的 spec／plan／tasks；對子功能 1 的修改限於題目數來源與移除開發用設定 | ✅ |

**Phase 0 前**：全部通過。

**Phase 1 後重新檢核**：全部通過。需留意：
- 新增依賴 **Google Drive API**（只讀中繼資料）以確認編輯權限（research R2）。使用者原本只提到 Sheets API；這是滿足 FR-007 的必要補充，不違反任何原則。
- 子功能 1 的測試 fixture `set_question_count` 改為載入假題庫；README 與子功能 1 的驗證文件中 `VIBE_DEV_QUESTION_COUNT` 段落改為「先匯入題目」。

## Design Blueprint（依 diagrams/）

| 圖中元素 | 實作位置 |
|----------|----------|
| 題目匯入畫面 (SF2) | `frontend/src/features/question-import/QuestionImportPanel.tsx`（放入 `TeacherConsole`） |
| 階段同步用戶端（新增 `questions_updated`） | `frontend/src/sync/PhaseSyncClient.ts`、`frontend/src/session/SessionProvider.tsx` |
| HTTP API（`/api/questions`） | `backend/app/api/routers/questions.py` |
| GuidedNotesImportService、ServiceAccountInfo | `backend/app/services/guided_notes_import.py` |
| GuidedNotesParser、ParseResult、SheetLayout | `backend/app/services/guided_notes_parser.py`（純函式 `parse(snapshot) -> ParseResult(questions, layouts)`，不 import 任何 I/O 模組；`SheetLayout` 定義於 `domain/question.py`） |
| Question、AnswerCell、GuidedNotesImport、ImportSummary | `backend/app/domain/question.py` |
| SpreadsheetRef、SpreadsheetSnapshot、SheetGrid、GridRange、`normalize_cell`、`to_a1` | `backend/app/domain/spreadsheet.py` |
| ImportError、ImportErrorCode | `backend/app/domain/import_error.py`（API 層轉成 `AppError`） |
| QuestionBank（實作 QuestionCountProvider） | `backend/app/services/question_bank.py`；`question_count.py` 只保留 Protocol |
| SheetsGateway（Protocol） | `backend/app/integrations/sheets_gateway.py` |
| GoogleSheetsGateway（真實版） | `backend/app/integrations/google_sheets.py` |
| ServiceAccountConfig | `backend/app/integrations/service_account.py` |
| FakeSheetsGateway（測試用） | `backend/tests/fakes/fake_sheets_gateway.py` |
| PhaseBroadcaster.broadcastQuestionsUpdated | `backend/app/services/broadcaster.py`（新增方法） |
| AppState.questionBank／importService／activityLock | `backend/app/state.py` |

### 圖表調整（Phase 1）

規劃時補充下列細節，已更新 `.puml` 並重新產生 PNG：
- `sf2-class.puml`：`SheetsGateway` 改為 Protocol，新增實作 `GoogleSheetsGateway` 與測試用 `FakeSheetsGateway`；`SheetGrid.cells` 改為
  不規則 `values` 並註明 Sheets API 特性；`CellRange` 改名 `GridRange`（0 起算、結束不含）；`Question` 增加 `numberValue`、`sheetName`；
  Parser 註解改為英文關鍵字以單字比對；`GuidedNotesImportService` 註明 Google 呼叫在執行緒中執行。
- `sf2-sequence.puml`：讀取改為 `spreadsheets.get`（merges）＋ `values.batchGet`；編輯權限改為 Drive API `files.get(capabilities.canEdit)`；
  Google 呼叫標示「在執行緒中執行」；`finally` 解除旗標維持不變。
- `system-component.puml`：新增外部系統 **Google Drive API**（確認編輯權限與檔案類型）。

## Project Structure

### Documentation (this feature)

```text
specs/002-guided-notes-import/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── http-api.md
│   ├── websocket.md
│   └── sheets-gateway.md      # 真實版與假版共同遵守的內部介面
├── samples/                   # 助教範本（無個資），自動測試與人工驗證共用
├── checklists/
│   └── requirements.md
└── tasks.md                   # /speckit-tasks 產生
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml                       # + google-api-python-client、google-auth、google-auth-httplib2；dev + openpyxl
├── app/
│   ├── config.py                        # 移除 VIBE_DEV_QUESTION_COUNT
│   ├── errors.py                        # + 匯入錯誤代碼的 HTTP 狀態與訊息
│   ├── state.py                         # + question_bank、import_service；question_count_provider = question_bank
│   ├── main.py                          # + 載入 ServiceAccountConfig、建立 gateway、掛載 questions router
│   ├── domain/
│   │   ├── spreadsheet.py               # SpreadsheetRef、SpreadsheetSnapshot、SheetGrid、GridRange、normalize_cell、to_a1
│   │   ├── question.py                  # Question、AnswerCell、GuidedNotesImport、ImportSummary、SheetLayout
│   │   └── import_error.py              # ImportError、ImportErrorCode
│   ├── services/
│   │   ├── guided_notes_parser.py       # 純函式 parse(snapshot)
│   │   ├── guided_notes_import.py       # GuidedNotesImportService（旗標、鎖、執行緒呼叫）
│   │   ├── question_bank.py             # QuestionBank（QuestionCountProvider）
│   │   ├── question_count.py            # 只保留 Protocol
│   │   └── broadcaster.py               # + broadcast_questions_updated（只送老師）
│   ├── integrations/
│   │   ├── sheets_gateway.py            # SheetsGateway Protocol
│   │   ├── google_sheets.py             # GoogleSheetsGateway（Sheets v4 + Drive v3，逾時 15 秒）
│   │   └── service_account.py           # ServiceAccountConfig.from_env()
│   └── api/
│       ├── schemas.py                   # + ImportRequest、ImportSummaryOut、ImportStatusOut
│       └── routers/
│           └── questions.py             # GET /api/questions/import-status、POST /api/questions/import
└── tests/
    ├── conftest.py                      # set_question_count 改為載入假題庫；+ fake_gateway fixture
    ├── fakes/
    │   └── fake_sheets_gateway.py
    ├── unit/
    │   ├── test_spreadsheet_ref.py
    │   ├── test_normalize_and_merges.py
    │   ├── test_guided_notes_parser.py  # 兩份範本（字串／數字題號）、無空白列、欄位與表頭不同、無表頭、中文數字、Notes、錯誤
    │   ├── test_question_bank.py
    │   ├── test_import_service.py       # 全有或全無、各錯誤、讀取不持鎖、最後持鎖確認
    │   ├── test_import_in_progress_flag.py  # 成功／預期錯誤／非預期例外 三種結束都解除旗標；同時匯入
    │   └── test_import_vs_open_answering_race.py
    ├── api/
    │   ├── test_questions_api.py        # 合約、權限、錯誤格式
    │   └── test_no_secrets_leak.py      # 回應與日誌不含金鑰內容
    └── ws/
        └── test_questions_updated.py    # 只送老師、2 秒內、學生收不到

frontend/src/
├── api/types.ts                         # + ImportSummary、ImportStatus、questions_updated
├── sync/PhaseSyncClient.ts              # + 分派 questions_updated
├── session/SessionProvider.tsx          # + questions 狀態
└── features/
    ├── question-import/
    │   ├── QuestionImportPanel.tsx      # email＋複製、連結輸入、錯誤（含 details）、摘要、可展開的辨識細節
    │   └── QuestionImportPanel.test.tsx
    └── teacher-console/TeacherConsole.tsx   # 放入 QuestionImportPanel

specs/002-guided-notes-import/samples/
└── 軟工期末專案_格式變化_測試.xlsx       # 實作階段以腳本產生（作答欄 E、表頭「題次／答案」、題號 Q1）

README.md                                # 刪除 VIBE_DEV_QUESTION_COUNT；新增服務帳戶設定、「必須是原生 Google 試算表」提醒
.gitignore                               # + secrets/、*service-account*.json、*-credentials.json
```

**Structure Decision**: 沿用子功能 1 的 `domain`／`services`／`api` 分層，新增 `integrations/` 存放唯一接觸外部 API 的程式；
解析器放在 `services/` 但保持純函式（不 import `integrations`），讓單元測試只需快照資料。前端新增一個 feature 資料夾並重用既有同步機制。

## Complexity Tracking

沒有違反 constitution 的項目，此節不需填寫。
