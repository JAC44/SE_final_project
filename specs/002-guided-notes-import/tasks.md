---

description: "Task list for 子功能 2 — 老師匯入 Guided Notes 題目"
---

# Tasks: 子功能 2 — 老師匯入 Guided Notes 題目（直接串接 Google Sheets）

**Input**: [plan.md](./plan.md)、[spec.md](./spec.md)、[research.md](./research.md)、[data-model.md](./data-model.md)、
[contracts/](./contracts/)、[quickstart.md](./quickstart.md)；藍圖 `diagrams/system-component.puml`、`diagrams/sf2-class.puml`、`diagrams/sf2-sequence.puml`

**Tests**: 使用者要求先寫測試（解析器為純函式、TDD）。後端 pytest 一律使用 `FakeSheetsGateway`，**不連網、不需金鑰**；前端 Vitest。

**Organization**: US1 匯入並確認題號（P1）、US2 錯誤可區分且全有或全無（P1）、US3 服務帳戶 email 與未設定金鑰（P2）、US4 重新匯入／同時匯入／與開啟搶答互斥（P2）。

## Format: `[ID] [P?] [Story] Description`

- **[P]**：可平行（不同檔案、不依賴未完成任務）；**[Story]**：所屬 User Story

## 全域約束（每個任務都適用）

- 解析器不得寫死任何儲存格／列／欄／工作表名稱（原則 IV）；`guided_notes_parser.py` 不得 import `integrations/` 或任何 I/O 模組。
- 服務帳戶金鑰內容不得出現在程式、文件、測試資料、HTTP 回應、WebSocket 訊息、日誌（原則 VI）；不轉傳 Google 原始錯誤訊息。
- 錯誤訊息文字一律照 [contracts/http-api.md](./contracts/http-api.md) 表格原文。
- 名稱對應 `diagrams/sf2-class.puml`（Python snake_case 對應 camelCase）。
- 子功能 1 的既有測試全部必須持續通過。

---

## Phase 1: Setup

- [X] T001 在 `backend/pyproject.toml` 新增相依 `google-api-python-client`、`google-auth`、`google-auth-httplib2`，dev 相依新增 `openpyxl`，執行 `uv sync` 更新 `backend/uv.lock`
- [X] T002 [P] 在根目錄 `.gitignore` 新增 `secrets/`、`*service-account*.json`、`*-credentials.json`（既有 `credentials.json`、`service-account*.json` 勿重複）
- [X] T003 [P] 撰寫 `backend/scripts/make_variation_sample.py`（openpyxl），產生 `specs/002-guided-notes-import/samples/軟工期末專案_格式變化_測試.xlsx` 並執行一次：工作表「練習」——`A1:D1` 合併標題「格式變化測試」；表頭在第 2 列：`A2`「題次」、`B2:D2` 合併「題目」、`E2`「答案」；`A3`=`Q1`、`A4:A5` 縱向合併=`Q2`、`A6`=`Q3`，題目敘述放 B 欄，`E4`、`E5` 填 `(1)`、`(2)`，其餘作答格空白，**沒有空白列**；另一工作表「說明」只在 `A1` 放「請依題號作答」——**刻意設計**：這一格同時含「題號」與「作答」兩類關鍵字，用來測試「同一格兩類都符合時不採用為表頭」，該工作表也沒有題號格，因此應被忽略。預期：3 題，`Q1→練習!E3`、`Q2→練習!E4、練習!E5`、`Q3→練習!E6`；「說明」無題目。同時新增 `specs/002-guided-notes-import/samples/README.md` 列出三份範本的來源（助教／腳本產生，無個資）與預期結果

---

## Phase 2: Foundational（阻擋所有 User Story）

- [X] T004 [P] 實作 `backend/app/domain/spreadsheet.py`（依 [data-model.md](./data-model.md)）：`SpreadsheetRef.parse(source)`（docs.google.com `/spreadsheets/d/<ID>`、drive.google.com `open?id=`／`/file/d/<ID>`、或整串 `[A-Za-z0-9_-]{20,}`；否則拋 `INVALID_LINK`）；`SpreadsheetSnapshot`、`SheetGrid`（`values` 不規則、`cell(r,c)` 超出範圍回 `""`、`merge_at(r,c)`、`last_row = max(len(values), merges 的 end_row)`）、`GridRange`（0 起算、結束不含）、`normalize_cell`（None→""、整數值 float `1.0`→`"1"`、字串 NFKC＋去前後空白）、`to_a1(r,c)`（`(4,6)`→`G5`）
- [X] T005 [P] 實作 `backend/app/domain/question.py`：`SheetLayout(sheet_name, header_row|None, number_column, answer_column, detected_by "HEADER"|"FALLBACK")`、`AnswerCell(sheet_name, cell, sub_index)`、`Question(number, number_value, order, sheet_name, number_cell, answer_cells)`、`GuidedNotesImport(spreadsheet_id, title, questions, layouts, imported_at)`、`ImportSummary` 與 `GuidedNotesImport.to_summary()`（`answer_cells` 輸出為 `工作表!儲存格`，`headerRow` 轉 1 起算、欄轉字母）
- [X] T006 [P] 實作 `backend/app/domain/import_error.py`（`ImportErrorCode` 11 個值、`ImportError(code, details, extra)`），並在 `backend/app/errors.py` 新增匯入錯誤的 HTTP 狀態與訊息表（照 contracts/http-api.md），提供 `import_error_to_app_error()`；匯入情境的 `PHASE_LOCKED` 訊息為「只有在「準備中」才能匯入題目」，組別情境維持原訊息；新增 `INTERNAL_ERROR` 500「匯入時發生未預期的錯誤，請稍後再試」
- [X] T007 [P] 建立 `backend/app/integrations/sheets_gateway.py`：`SheetsGateway` Protocol（`service_account_email()`、`fetch_snapshot(ref)`、`ensure_editable(ref)`，皆同步）
- [X] T008 [P] 實作 `backend/app/integrations/service_account.py` 的 `ServiceAccountConfig.from_env(env)`：讀 `GOOGLE_APPLICATION_CREDENTIALS`，以 scopes `spreadsheets`＋`drive.metadata.readonly` 載入；`configured`、`email`、`problem`（「未設定環境變數 GOOGLE_APPLICATION_CREDENTIALS」／「金鑰檔不存在」／「不是有效的服務帳戶金鑰」）；credentials 為私有屬性，`__repr__` 只顯示 `configured` 與 `email`，任何例外都不得把檔案內容帶進訊息
- [X] T009 實作 `backend/tests/fakes/fake_sheets_gateway.py`（依 [contracts/sheets-gateway.md](./contracts/sheets-gateway.md)）：`from_xlsx(path, numbers="string"|"number")` 與 `from_rows(title, sheets)`，必須模擬 Sheets API 4 項特性——(1) 每列尾端空白省略、中間空白列為 `[]`、尾端空白列整列省略；(2) 數字為字串或數字（`"number"` 時整數題號輸出為 `1` 或 `1.0`）；(3) 合併只放 `merges`、0 起算結束不含、合併內只有左上角有值；(4) 所有工作表依順序列出。選項：`email`、`fail_on_fetch`、`fail_on_edit_check`、`can_edit`、`raise_unexpected`、`gate: threading.Event`、`calls`（依賴 T004、T007）
- [X] T010 撰寫 `backend/tests/unit/test_spreadsheet_model.py`（依賴 T009 的 `FakeSheetsGateway`，須在 T009 完成後進行）：`SpreadsheetRef.parse` 各種連結與無效輸入；`normalize_cell`；`to_a1`；`SheetGrid.cell` 超出範圍；`last_row` 含 merges；並以兩份範本驗證 `FakeSheetsGateway` 的 4 項特性（例如單題版第 6 列為 `[]`、第 16 列不存在、`B5:B6` 轉為 `GridRange(4,6,1,2)`、`numbers="number"` 時 `B5` 為數字）
- [X] T011 實作 `backend/app/services/question_bank.py` 的 `QuestionBank`（實作 `QuestionCountProvider`；`get_question_count()` 回傳**題號數**、未匯入為 0；`replace()`、`current()`、`summary()`、`answer_cells_of(number)`），在 `backend/app/state.py` 建立 `question_bank` 並令 `question_count_provider = question_bank`
- [X] T012 移除 `VIBE_DEV_QUESTION_COUNT`（FR-022）：刪除 `backend/app/config.py` 的 `read_dev_question_count` 與常數、`backend/app/services/question_count.py` 只保留 Protocol、`backend/app/main.py` 不再呼叫 `build_question_count_provider`；`backend/tests/conftest.py` 的 `set_question_count(n)` 改為把 n 題的假 `GuidedNotesImport` 放進 `state.question_bank`；刪除 `README.md` 的「示範題目數」一節；在 `specs/001-login-group-phase-sync/quickstart.md` 與 `manual-verification.md` 提到 `VIBE_DEV_QUESTION_COUNT` 處加註「已由子功能 2 取代：請先匯入題目」。執行 `cd backend; uv run pytest`，**子功能 1 全部測試須通過**（依賴 T005、T011）
- [X] T013 在 `backend/app/services/broadcaster.py` 新增 `broadcast_questions_updated(summary)`：只送老師連線 `{"type":"questions_updated","summary":...}`
- [X] T014 [P] 前端基礎：`frontend/src/api/types.ts` 新增 `ImportSummary`、`ImportStatus`、`questions_updated` 訊息型別；`frontend/src/sync/PhaseSyncClient.ts` 分派 `questions_updated`；`frontend/src/session/SessionProvider.tsx` 新增 `questions` 狀態（老師專用）

**Checkpoint**: 子功能 1 測試全數通過、假版 gateway 與資料模型就緒

---

## Phase 3: User Story 1 — 匯入並確認題號 (P1) 🎯 MVP

**Goal**: 貼連結或 ID 匯入，正確辨識題號與作答格（含題組），顯示摘要與可展開的辨識細節，其他老師分頁同步，之後可開啟搶答。

**Independent Test**: 以假版 gateway 載入題組版範本，`POST /api/questions/import` 回 4 題、作答格 G5、G6／G8、G9／G11／G13；`open-answering` 成功。

### Tests (write first, must fail)

- [ ] T015 [P] [US1] 撰寫 `backend/tests/unit/test_guided_notes_parser.py`（純函式，只用 `FakeSheetsGateway.fetch_snapshot()` 產生快照）：兩份範本 × `numbers="string"`／`"number"` 的題數與每個作答格位置（data-model「預期辨識結果」）、layout 為表頭列 4（0 起算 3）、題號欄 B、作答欄 G、`HEADER`；格式變化範本（T003 的預期）；`from_rows` 建立的：沒有空白列的題組、作答欄在不同位置且表頭為「題次／答案」、沒有表頭（備援：作答欄為題號區域最右欄，橫向合併取最左欄）、題號格式全清單（`1`、`1.`、`1、`、`1)`、`(1)`、`（1）`、`Q.1`、`Q 1`、`第 1 題`、全形 `１`、`一`、`（一）`、`一、`、`第一題`、`二十三`）、表頭「Notes」不被當成「No」、`Question No`／`Ans`／`Response` 以單字比對、表頭格超過 10 字不算表頭、單字元 `Q`／`答`／`#` 須整格相等、同一格同時符合題號類與作答類時不採用為表頭（例如格式變化範本「說明」工作表 `A1`「請依題號作答」）、作答欄 `（1）` 佔位符不視為題號、多工作表題號依工作表順序
- [ ] T016 [P] [US1] 撰寫 `backend/tests/unit/test_import_service.py` 成功路徑：題庫被整批取代、回傳 `ImportSummary`；`replace` 時 `state.activity_lock.locked()` 為 True；以 `gate` 讓讀取暫停時 `activity_lock` 未被持有；廣播在釋放鎖之後
- [ ] T017 [P] [US1] 撰寫 `backend/tests/api/test_questions_api.py`（成功與權限）與 `backend/tests/ws/test_questions_updated.py`：`POST /api/questions/import` 200 與 `ImportSummary` 格式；`GET /api/questions/import-status` 的 `current`；學生 403、無 token 401；`questions_updated` 2 秒內送到兩個老師連線、學生收不到；匯入後 `open-answering` 200、匯入前 409 `NO_QUESTIONS`
- [ ] T018 [P] [US1] 撰寫 `frontend/src/features/question-import/QuestionImportPanel.test.tsx`（成功）：送出中按鈕停用；成功後顯示題數、作答格總數、題號與各題作答格數；「辨識細節」預設收合，展開後顯示 `學習單!G5` 等位置與表頭列／題號欄／作答欄／辨識方式；收到 `questions_updated` 後更新

### Implementation

- [ ] T019 [US1] 實作 `backend/app/services/guided_notes_parser.py` 的 `ParseResult(questions, layouts)` 與純函式 `parse(snapshot) -> ParseResult`（失敗時拋 `ImportError`，不回傳部分結果），依 research R8、R9：表頭判定（`normalize_cell` 後去內部空白 ≤ 10 字；中文關鍵字包含比對；英文 `No`、`Question No`、`Answer`、`Ans`、`Response` 以字母邊界單字比對；`#`、`Q`、`答` 整格相等；同格兩類皆符合則不採用）→ 備援規則 → 題號格（整格比對、題號數值換算含中文 1～99）→ 分隔列／空白列分類 → 涵蓋範圍 → 作答格（合併左上角、縱向延續略過、左側合併覆蓋則不算）；本任務先完成成功路徑，使 T015 通過
- [ ] T020 [US1] 實作 `backend/app/integrations/google_sheets.py` 的 `GoogleSheetsGateway`（依 contracts/sheets-gateway.md、research R1～R4）：`spreadsheets.get`（`fields` 取標題、工作表屬性、merges）＋ `values.batchGet`（工作表名以單引號跳脫、`FORMATTED_VALUE`、`ROWS`）、Drive v3 `files.get(fields="mimeType,capabilities/canEdit", supportsAllDrives=True)`、`AuthorizedHttp(httplib2.Http(timeout=15))`、`build(..., static_discovery=True)`、每次呼叫建立新 service；Google 錯誤依 research R3 表格轉成 `ImportError`，日誌只記 HTTP 狀態與 reason
- [ ] T021 [US1] 實作 `backend/app/services/guided_notes_import.py` 的 `GuidedNotesImportService`（research R10）：`_import_in_progress` 檢查並在第一個 `await` 前設為 True → `try:` 前置確認準備中 → 金鑰（`KEY_NOT_CONFIGURED`）→ `SpreadsheetRef.parse` → `anyio.to_thread.run_sync(gateway.fetch_snapshot)` → `to_thread(gateway.ensure_editable)` → `parse` → `async with state.activity_lock:` 再確認準備中並 `question_bank.replace()` → 釋放後 `broadcast_questions_updated` → `finally:` 旗標設回 False；`service_account_info()`；在 `backend/app/state.py` 建立 `import_service`（gateway 由建構參數注入）
- [ ] T022 [US1] 在 `backend/app/api/schemas.py` 新增 `ImportRequest(source)`、`ImportSummaryOut`、`ImportStatusOut`，實作 `backend/app/api/routers/questions.py`（兩個端點皆 `require_teacher`；`ImportError` → `import_error_to_app_error`；非預期例外 → 500 `INTERNAL_ERROR`），在 `backend/app/main.py` 掛載 router 並以 `ServiceAccountConfig.from_env()` 建立 `GoogleSheetsGateway`；`backend/tests/conftest.py` 新增 `fake_gateway` fixture 把假版注入 `state.import_service`（預設所有測試都用假版），並新增 autouse fixture 以 `monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)` 在**每個測試建立 app 之前**移除該環境變數，確保測試絕不讀取開發機上的真實金鑰
- [ ] T023 [US1] 實作 `frontend/src/features/question-import/QuestionImportPanel.tsx`（連結輸入、匯入按鈕、成功摘要、`<details>` 辨識細節），進入時呼叫 `GET /api/questions/import-status`，訂閱 `SessionProvider.questions`；放入 `frontend/src/features/teacher-console/TeacherConsole.tsx`

**Checkpoint**: US1 可獨立運作（以假版 gateway）

---

## Phase 4: User Story 2 — 錯誤可區分、全有或全無 (P1)

**Goal**: 每類錯誤各有固定代碼與訊息，任何失敗題庫都維持原狀。

**Independent Test**: 先匯入單題版（6 題），再以各種錯誤匯入，每次 HTTP 狀態與訊息不同，題庫仍為 6 題。

- [ ] T024 [P] [US2] 在 `backend/tests/unit/test_guided_notes_parser.py` 新增錯誤案例：全部工作表無題號 → `NO_QUESTIONS_FOUND`；`CONTENT_MISMATCH` 的 `details` 逐條格式為「工作表!儲存格：原因」，涵蓋「題號 {n} 沒有作答格」（題目敘述橫向合併蓋過作答欄）、「題號 {n} 重複（另見 …）」（`1` 與 `Q1` 數值相同）、「題號欄有無法辨識的內容「…」」、「作答格跨越題號 {a} 與 {b}」、「題數 {n} 超過上限 200」，且多個問題一次全部列出
- [ ] T025 [P] [US2] 撰寫 `backend/tests/api/test_import_errors.py`：以假版 `fail_on_fetch`／`fail_on_edit_check`／`can_edit=False` 及無效連結逐一觸發 `INVALID_LINK`、`SPREADSHEET_NOT_FOUND`、`NOT_A_SPREADSHEET`、`NO_ACCESS`、`EDIT_PERMISSION_REQUIRED`、`NO_QUESTIONS_FOUND`、`CONTENT_MISMATCH`、`SHEETS_UNAVAILABLE`，斷言 HTTP 狀態、訊息原文與額外欄位（`serviceAccountEmail`、`acceptableFormats`、`details`）；每次失敗後題庫與 `get_question_count()` 不變、未送出 `questions_updated`；讀取失敗時 `calls` 中沒有 `ensure_editable`
- [ ] T026 [P] [US2] 撰寫 `backend/tests/unit/test_google_sheets_errors.py`（不連網）：以 monkeypatch 替換 service 物件，用 `googleapiclient.errors.HttpError` 偽造 404、403 `PERMISSION_DENIED`、400 `FAILED_PRECONDITION`、403 `accessNotConfigured`、503、429，以及 `socket.timeout`、`httplib2.ServerNotFoundError`、Drive `canEdit=false`、`mimeType` 非試算表，斷言對應的 `ImportErrorCode` 與 `details`，且錯誤中不含 Google 原始訊息
- [ ] T027 [P] [US2] 在 `frontend/src/features/question-import/QuestionImportPanel.test.tsx` 新增：各錯誤代碼顯示 `message`、`CONTENT_MISMATCH` 列出 `details`、`NO_ACCESS`／`EDIT_PERMISSION_REQUIRED` 顯示服務帳戶 email；失敗後原本的摘要仍顯示
- [ ] T028 [US2] 補齊 `backend/app/services/guided_notes_parser.py` 的錯誤收集（全部問題收集後一次拋出 `CONTENT_MISMATCH`），並修正 `backend/app/integrations/google_sheets.py` 的錯誤對應，使 T024～T026 通過
- [ ] T029 [US2] 在 `frontend/src/features/question-import/QuestionImportPanel.tsx` 實作錯誤區塊（`ErrorMessage`＋`details` 清單＋email），失敗時保留原摘要

**Checkpoint**: US1、US2 皆可獨立驗證

---

## Phase 5: User Story 3 — 服務帳戶 email 與未設定金鑰 (P2)

**Goal**: 畫面顯示 email 並可複製；未設定金鑰時明確提示、匯入停用、其他功能不受影響；金鑰內容絕不外洩。

**Independent Test**: 未設定 `GOOGLE_APPLICATION_CREDENTIALS` 時 `import-status` 回 `configured:false` 與設定說明、匯入回 503 `KEY_NOT_CONFIGURED`，子功能 1 功能正常。

- [ ] T030 [P] [US3] 撰寫 `backend/tests/unit/test_service_account.py`：環境變數未設定、檔案不存在、內容不是有效金鑰、有效金鑰（測試中以 `rsa.newkeys` 動態產生 key 寫入 `tmp_path` 的 JSON，**不進 repo**）四種情況的 `configured`／`email`／`problem`；`repr()` 不含 `private_key`
- [ ] T031 [P] [US3] 撰寫 `backend/tests/api/test_no_secrets_leak.py`：以 T030 的動態假金鑰建立 app，觸發 `import-status`、成功匯入、每一類匯入錯誤與非預期例外，斷言所有 HTTP 回應、WebSocket 訊息與 `caplog` 日誌都不含金鑰的 `private_key` 內容、`private_key_id` 與 `BEGIN PRIVATE KEY`；另加一個斷言：在預設 fixture 下（未明確設定假金鑰的測試）`os.environ` 中沒有 `GOOGLE_APPLICATION_CREDENTIALS`，且 `ServiceAccountConfig.from_env()` 回傳 `configured=False`，證明測試不會讀到開發機的真實金鑰
- [ ] T032 [P] [US3] 撰寫 `backend/tests/api/test_key_not_configured.py`：未設定金鑰時 `import-status` 200、`configured:false`、`setupHint` 含原因；`POST import` 503 `KEY_NOT_CONFIGURED` 且含 `setupHint`；老師登入、學生加入、組別管理、階段切換仍正常
- [ ] T033 [P] [US3] 在 `frontend/src/features/question-import/QuestionImportPanel.test.tsx` 新增：顯示 email 與「複製」（mock `navigator.clipboard.writeText`，成功顯示「已複製」，失敗時選取 email 文字）；`configured:false` 時顯示設定說明且匯入按鈕停用
- [ ] T034 [US3] 完成 `backend/app/services/guided_notes_import.py` 的 `service_account_info()` 與 `setupHint` 文字、`backend/app/main.py` 啟動時金鑰問題只記錄 `problem`；在 `QuestionImportPanel.tsx` 實作 email 顯示、複製按鈕與未設定狀態，使 T030～T033 通過

---

## Phase 6: User Story 4 — 重新匯入、同時匯入、與開啟搶答互斥 (P2)

**Goal**: 準備中可重新匯入並完全取代；同時只允許一個匯入且旗標必定解除；匯入與開啟搶答不交錯；非準備中拒絕匯入。

**Independent Test**: 匯入題組版再匯入單題版，題庫只剩 6 題；開啟搶答後匯入回 409 `PHASE_LOCKED`。

- [ ] T035 [P] [US4] 撰寫 `backend/tests/unit/test_import_in_progress_flag.py`：`@pytest.mark.parametrize` 三種結束情況——**成功**、**預期錯誤**（`NO_QUESTIONS_FOUND`）、**非預期例外**（假版 `raise_unexpected=True` 拋 `RuntimeError`）——每種結束後 `_import_in_progress` 為 False，且立刻再匯入**不會**得到 `IMPORT_IN_PROGRESS`；另以 `gate` 讓第一次匯入停在讀取中，第二次（模擬另一個老師分頁經 API）立即得到 409 `IMPORT_IN_PROGRESS`，放行後題庫只反映第一次；API 層非預期例外回 500 `INTERNAL_ERROR` 且旗標已解除
- [ ] T036 [P] [US4] 撰寫 `backend/tests/unit/test_import_vs_open_answering_race.py`：(a) 匯入以 `gate` 停在讀取中時 `open_answering`（題庫已有舊題目）可立即完成，放行後匯入得到 `PHASE_LOCKED` 且題庫不變；(b) 匯入完成後 `open_answering` 以新題數判斷；(c) 非準備中三個階段匯入皆回 `PHASE_LOCKED`「只有在「準備中」才能匯入題目」；(d) 題組版→單題版重新匯入後不殘留任何舊題目與作答格；(e) 匯入服務與 `ActivityPhaseManager` 使用同一個 `state.activity_lock`
- [ ] T037 [P] [US4] 在 `frontend/src/features/question-import/QuestionImportPanel.test.tsx` 新增：階段非「準備中」時匯入按鈕停用並顯示原因；收到 `IMPORT_IN_PROGRESS` 顯示「已有匯入正在進行，請稍候」
- [ ] T038 [US4] 依測試補齊 `backend/app/services/guided_notes_import.py`（若 T035、T036 有失敗）與 `QuestionImportPanel.tsx` 依 `SessionProvider.phase` 停用匯入

---

## Phase 7: Polish & Cross-Cutting

- [ ] T039 [P] 更新根目錄 `README.md`：服務帳戶建立與啟用 **Google Sheets API、Google Drive API**、`GOOGLE_APPLICATION_CREDENTIALS` 設定（金鑰放 repo 以外）、**「貼上的連結必須是原生 Google 試算表，不是上傳的 .xlsx（需先另存為 Google 試算表）」**、匯入操作說明
- [ ] T040 [P] 擴充 `frontend/src/test/noBrowserStorage.test.tsx`：匯入流程（含複製 email、展開辨識細節）同樣不呼叫 Cookie、localStorage、sessionStorage、IndexedDB
- [ ] T041 執行 `cd backend; uv run pytest` 與 `cd frontend; npm test`、`npm run build`，全部通過（含子功能 1 全部測試）；修正失敗項目
- [ ] T042 機敏資料檢查：`git log -p` 與工作目錄搜尋 `private_key`、`BEGIN PRIVATE KEY`、`private_key_id` 為 0 筆（測試動態產生的金鑰不得被寫入 repo）；確認 `samples/` 三份 .xlsx 無個資
- [ ] T043 建立人工驗證**模板** `specs/002-guided-notes-import/manual-verification.md`：依 [quickstart.md](./quickstart.md) §3 列出 7 份試算表的準備檢查欄，§4 的 M1～M13 每列含「操作／預期結果／實際結果／通過或失敗／備註」，頂端留「執行者、日期、後端 commit、使用的服務帳戶 email（可公開）」欄位；**計時欄位**：M2 加「找到並複製 email 的秒數（須 ≤ 60 秒，SC-007）」、M4 與 M6 加「送出到顯示題號清單的秒數（須 ≤ 10 秒，SC-003）」、M4 加「其他老師分頁更新的秒數（須 ≤ 2 秒，FR-020）」；**所有結果與計時欄留空，不代填**
- [ ] T044 圖表與程式碼一致性驗證（constitution 原則 VIII）：依 [quickstart.md](./quickstart.md) §5 逐項比對 `diagrams/sf2-class.puml`、`diagrams/sf2-sequence.puml`、`diagrams/system-component.puml` 與實作（類別、方法、流程順序、旗標與鎖、Google Sheets／Drive API 相依），結果記錄於 `specs/002-guided-notes-import/diagram-consistency.md`；不一致時修正程式或更新 `.puml` 並執行 `java -jar plantuml.jar "./diagrams/*.puml"` 重新產生 PNG
- [ ] T045 **【由人執行，不可由 AI 填寫】** 真實 Google 試算表人工驗證（constitution 原則 X）：由組員依 [quickstart.md](./quickstart.md) §1、§3 準備服務帳戶與 7 份試算表，實際操作 §4 的 M1～M13，在 `specs/002-guided-notes-import/manual-verification.md`（T043 的模板）逐列填寫實際結果、通過或失敗、備註與所有計時欄位，並填寫執行者與日期。AI 不得代為操作、推測或填寫任何結果。**此任務完成且全部通過前，不可合併子功能 2 的 PR**

---

## Dependencies & Execution Order

- **Setup → Foundational → User Stories → Polish**。T012（移除 VIBE_DEV 並跑子功能 1 測試）必須在任何 User Story 之前完成。
- **US1** 只依賴 Foundational；**US2** 的後端測試可與 US1 平行撰寫，但 T028 需 T019、T020 先完成；**US3** 依賴 T021、T022（服務與路由存在）；**US4** 依賴 T021。
- 同檔案依序：`guided_notes_parser.py` T019 → T028；`guided_notes_import.py` T021 → T034 → T038；`QuestionImportPanel.tsx` T023 → T029 → T034 → T038；`QuestionImportPanel.test.tsx` T018 → T027 → T033 → T037；`state.py` T011 → T021；`conftest.py` T012 → T022。
- T044 必須在所有實作完成後執行；T045（由人執行的人工驗證）在 T044 之後，完成並全部通過前不可合併 PR。

### Parallel Opportunities

- Setup：T002、T003；Foundational：T004～T008、T014（T010 須等 T009）
- 各 Story 標 [P] 的測試可同時撰寫（例如 US2 的 T024～T027；US3 的 T030～T033；US4 的 T035～T037）

## Implementation Strategy

1. Setup + Foundational（含 T012：子功能 1 測試在移除 VIBE_DEV 後仍全綠）
2. **MVP = US1**：以假版 gateway 完成辨識與匯入；再以真實試算表抽測 M4、M5
3. US2 → US3 → US4 逐步加入，每個 checkpoint 跑全部測試
4. Polish：README、機敏資料檢查、人工驗證模板、圖表一致性
5. 由組員執行真實 Google 試算表人工驗證（T045），全部通過後才合併 PR
