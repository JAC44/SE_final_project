# Phase 0 Research: 子功能 2 — 老師匯入 Guided Notes 題目

**Date**: 2026-11-23 | **Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

技術棧沿用子功能 1（React + FastAPI + 記憶體），新增 Google Sheets 存取（使用者指定 `google-api-python-client`、`google-auth`、
環境變數 `GOOGLE_APPLICATION_CREDENTIALS`）。本文件記錄在此前提下仍需決定的設計問題；Technical Context 沒有遺留 NEEDS CLARIFICATION。

---

## R1. 讀取 Google 試算表的 API 呼叫

- **Decision**: `SheetsGateway.fetch_snapshot()` 依序呼叫兩次 Sheets API v4：
  1. `spreadsheets.get(spreadsheetId, fields="spreadsheetId,properties.title,sheets(properties(sheetId,title,index),merges)")`
     ——取得試算表名稱、所有工作表（含隱藏）與每個工作表的 `merges`；
  2. `spreadsheets.values.batchGet(ranges=[每個工作表名稱], valueRenderOption=FORMATTED_VALUE, majorDimension=ROWS)`
     ——一次取回所有工作表的儲存格顯示值。工作表名稱以單引號包住並跳脫（`'學習單'`），避免名稱含空白或特殊字元。
- **Rationale**: 符合使用者指定的「spreadsheets.get 含 merges 與 values」；兩次呼叫的資料量遠小於 `includeGridData=true`
  （不需要格式、註解等資訊），100 題的表單在 10 秒內完成（SC-003）。`FORMATTED_VALUE` 讓數字題號以畫面顯示的文字回傳（`1` 而非 `1.0`），
  但解析器仍須能處理數字型別（R6），以免日後改用其他 render option 或假版資料時出錯。
- **Alternatives considered**: `includeGridData=true` 單次呼叫（回應大、需逐格取 `formattedValue`）；只用 `values.get` 不取 merges
  （無法辨識縱向合併的題號格與分隔列）。

## R2. 確認「編輯權限」與「不是 Google 試算表」

- **Decision**: 編輯權限以 **Google Drive API v3** `files.get(fileId, fields="mimeType,capabilities/canEdit", supportsAllDrives=true)` 判斷：
  `capabilities.canEdit == false` → `EDIT_PERMISSION_REQUIRED`。「不是 Google 試算表」由 Sheets API 讀取時回傳的
  `400 FAILED_PRECONDITION`（「This operation is not supported for this document」）判斷，Drive 的 `mimeType` 不是
  `application/vnd.google-apps.spreadsheet` 時亦同。
  - 服務帳戶 scope：`https://www.googleapis.com/auth/spreadsheets`（子功能 5 寫回也需要）＋ `https://www.googleapis.com/auth/drive.metadata.readonly`。
  - 需在 Google Cloud 專案啟用 **Google Sheets API** 與 **Google Drive API**（寫入 README 與 quickstart）。
- **Rationale**: Sheets API 本身沒有「查詢目前身分是否可編輯」的唯讀方法；嘗試寫入一個無意義的變更會留下修訂紀錄，不可接受。
  Drive 的 `capabilities.canEdit` 是唯讀查詢，且只需要中繼資料唯讀權限。
- **Alternatives considered**: 匯入時不檢查、留給子功能 5 寫回時才失敗（違反 FR-007）；以 `batchUpdate` 送空請求試探（API 會直接回 400，無法判斷權限）。

## R3. Google API 錯誤 → 匯入錯誤代碼

| 來源 | 狀況 | 匯入錯誤 |
|------|------|----------|
| 連結解析 | 無法取得試算表 ID | `INVALID_LINK` |
| Sheets `spreadsheets.get` | 404 | `SPREADSHEET_NOT_FOUND` |
| Sheets `spreadsheets.get` | 403 `PERMISSION_DENIED` | `NO_ACCESS` |
| Sheets `spreadsheets.get` | 400 `FAILED_PRECONDITION`（不支援此文件） | `NOT_A_SPREADSHEET` |
| Drive `files.get` | `mimeType` 不是 Google 試算表 | `NOT_A_SPREADSHEET` |
| Drive `files.get` | `capabilities.canEdit == false` | `EDIT_PERMISSION_REQUIRED` |
| 任一 API | 403 且原因為 API 未啟用（`accessNotConfigured`／`SERVICE_DISABLED`） | `SHEETS_UNAVAILABLE`（`details` 註明需啟用的 API） |
| 任一 API | 429、5xx、逾時、DNS／連線失敗 | `SHEETS_UNAVAILABLE` |
| 金鑰 | 環境變數未設定、檔案不存在、內容不是有效的服務帳戶金鑰 | `KEY_NOT_CONFIGURED` |

- 每次 HTTP 請求逾時 15 秒，不自動重試（老師可手動再按一次）。
- 回給前端的訊息一律使用本系統的固定文字（[contracts/http-api.md](./contracts/http-api.md)），**不轉傳** Google 原始錯誤內容；
  原始錯誤只記錄 HTTP 狀態與 reason 到伺服器日誌，且不含憑證。

## R4. 同步的 Google 用戶端與非同步伺服器

- **Decision**: `google-api-python-client` 是同步（阻塞）程式庫，`GuidedNotesImportService` 以 `anyio.to_thread.run_sync`
  在執行緒中呼叫 `SheetsGateway` 的方法；每次匯入建立一個新的 service 物件（httplib2 物件非執行緒安全）。
  以 `google_auth_httplib2.AuthorizedHttp(credentials, http=httplib2.Http(timeout=15))` 設定逾時，`build(..., static_discovery=True)`
  使用套件內建的 discovery 文件，不額外連網。
- **Rationale**: 讀取期間事件迴圈不被阻塞，WebSocket 推送與其他 API 照常運作（spec Assumptions「匯入期間不阻擋其他操作」）。
- **Alternatives considered**: 自行用 `httpx` 呼叫 REST（使用者已指定官方套件）；在事件迴圈中直接呼叫（會讓所有連線卡住數秒）。

## R5. 服務帳戶憑證與機敏資料

- **Decision**:
  - `ServiceAccountConfig.from_env()` 在 `create_app()` 時讀取 `GOOGLE_APPLICATION_CREDENTIALS`，以
    `google.oauth2.service_account.Credentials.from_service_account_file(path, scopes=...)` 載入；成功時保存 credentials 物件與
    `service_account_email`，失敗時記錄原因（`未設定環境變數`／`檔案不存在`／`不是有效的服務帳戶金鑰`），**不保存、不輸出檔案內容**。
  - 未設定時系統照常啟動，`SheetsGateway` 為「未設定」狀態，匯入回 `KEY_NOT_CONFIGURED`；設定變更需重新啟動後端。
  - `.gitignore` 增加 `secrets/` 與 `*service-account*.json`、`*-credentials.json`；README 建議把金鑰放在 repo 以外的資料夾。
  - 自動測試 `test_no_secrets_leak`：以一份測試用的假金鑰檔（自產的 RSA key，於測試中動態生成、不進 repo）觸發各種錯誤，
    斷言 HTTP 回應、WebSocket 訊息與 `caplog` 日誌中都不含 `private_key` 內容。
- **Rationale**: 符合原則 VI 與 FR-023～FR-025；email 可公開顯示。
- **Alternatives considered**: 把金鑰內容放環境變數（容易被印出或寫進 shell 歷史）；每次匯入才讀檔（錯誤會延後到匯入時才發現，畫面無法提前顯示 email）。

## R6. 試算表資料結構與 Sheets API 的特性

- **Decision**: 定義與 Sheets API 回應一致的 `SpreadsheetSnapshot`／`SheetGrid`（見 [data-model.md](./data-model.md)），
  解析器只依賴這個結構：
  - `values` 為不規則二維陣列：每列**尾端空白儲存格被省略**；中間的空白列為 `[]`，**尾端的空白列整列省略**；
    存取超出範圍的位置一律視為空字串。
  - 儲存格值可能是字串或數字（`1`、`1.0`），解析器以 `normalize_cell()` 統一：整數值的數字轉成不帶小數的字串，字串做 NFKC
    （全形轉半形、`（1）` → `(1)`）並去除前後空白。
  - `merges` 為 `GridRange`：`startRowIndex`、`endRowIndex`、`startColumnIndex`、`endColumnIndex`，**0 起算、結束不含**；
    合併範圍內只有左上角有值。
  - 工作表的「最後一列」＝ `max(len(values), 所有 merges 的 endRowIndex)`。
- **Rationale**: 讓解析器對真實 API 與假版資料行為完全相同，單元測試的結論可直接套用到線上試算表。

## R7. 假版 SheetsGateway（自動測試不連網）

- **Decision**: `backend/tests/fakes/fake_sheets_gateway.py` 實作與真實版相同的 `SheetsGateway` Protocol：
  - `from_xlsx(path, numbers="string"|"number")`：以 `openpyxl` 讀取 `samples/` 的 .xlsx，轉成 `SpreadsheetSnapshot`，
    並**模擬 Sheets API**：去除每列尾端空白、尾端空白列整列省略、中間空白列為 `[]`、合併範圍轉為 0 起算／結束不含、
    數字依參數輸出為字串（`"1"`）或數字（`1`／`1.0`）。
  - `from_rows(...)`：以程式直接建立表單，用於「沒有空白列的題組」「欄位與表頭不同」「沒有表頭（備援）」「中文數字題號」
    「表頭含 Notes」與各類錯誤情境。
  - 可設定 `fail_with=<匯入錯誤代碼>`、`raise_unexpected=True`（拋出非預期例外）、`can_edit=False`、`gate=threading.Event`（假版在執行緒中被呼叫，故用執行緒事件）
    （讓讀取停在中途，用來測試「匯入進行中」與鎖的競態）。
  - `openpyxl` 只加入後端 dev 相依，正式程式不讀 .xlsx（spec：系統本身不讀取 .xlsx 檔）。
- **Rationale**: 使用者要求自動測試以假版進行且不連網；同一份 .xlsx 同時以字串與數字兩種題號型別各跑一次，確保解析器兩種都能處理。
- **Alternatives considered**: 錄製真實 API 回應做成 JSON fixture（需要真實金鑰才能更新，且含試算表 ID）。

## R8. 表頭與題號的比對規則

- **Decision**（實作 FR-008、FR-010 與使用者補充）：
  - 所有比對前先 `normalize_cell()`（NFKC、去前後空白），表頭格判定再去除內部空白後須 ≤ 10 字。
  - **中文關鍵字以「包含」比對**：題號類 `題號`、`編號`、`題次`、`序號`；作答類 `作答`、`答案`、`回答`、`解答`、`填答`、`作答區`。
  - **英文關鍵字以「單字」比對**（不分大小寫，正規表示式 `(?<![A-Za-z])No(?![A-Za-z])` 這類以字母邊界判斷）：
    題號類 `No`、`Question No`；作答類 `Answer`、`Ans`、`Response`。因此 `No.`、`Q No` 符合，`Notes`、`Answering` 不符合。
  - **單字元關鍵字只接受整格完全相等**：題號類 `#`、`Q`；作答類 `答`。
  - 同一格同時符合兩類時不採用（避免把「題號答案」之類的標題當成表頭）。
  - 題號格式以 `^...$` 整格比對（比對前去除內部空白，所以 `Q 1`、`第 1 題` 也符合）：
    `\d+`、`\d+[.、)]`、`\(\d+\)`、`Q\.?\d+`、`第\d+題`，以及中文數字 `[一二三四五六七八九十]+`、`\([中文數字]\)`、`[中文數字]、`、`第[中文數字]題`
    （中文數字至少支援 1～99，例如 `十二`、`二十三`）。
  - **題號唯一性以「題號數值」判斷**：`1`、`1.`、`Q1`、`第一題` 的數值都是 1，在同一份試算表中出現兩次即為「題號重複」。
    畫面顯示保留表單原本的寫法。
- **Rationale**: 依使用者補充以單字比對英文，避免 `Notes` 誤判為 `No`；以數值判斷唯一性可抓出「同一題號用不同寫法重複」的錯誤。
- **Alternatives considered**: 以顯示文字判斷唯一性（`1` 和 `1.` 會被當成兩題）；英文也用包含比對（`Notes` 誤判）。

## R9. 解析演算法（GuidedNotesParser，純函式）

- **Decision**: `parse(snapshot) -> ParseResult(questions, layouts)`，失敗時拋 `ImportError`；不做任何 I/O。每個工作表：
  1. **版面**：由上而下找第一個表頭列（R8）；找到則題號欄、作答欄取表頭格所在欄（合併取最左欄），內容起始列為表頭列下一列。
     找不到則套用備援：題號欄＝整格符合題號格式之儲存格中最左側的欄（排除屬於跨多欄合併的儲存格），內容起始列為該欄第一個題號格所在列；
     作答欄＝題號區域（排除分隔列與空白列）中有內容或被合併覆蓋的最右側欄，若屬橫向合併則取合併最左欄；作答欄必須在題號欄右側，否則該工作表視為沒有題目。
  2. **題號格**：內容起始列以下、題號欄中整格符合題號格式的儲存格（只看合併左上角）；題號欄中其他非空儲存格（不在表頭列以上）記為「題號欄有無法辨識的內容」。
  3. **列的分類**（只看題號欄到「該工作表最右側有內容或合併的欄」之間）：
     - 分隔列：該列沒有任何內容，且有一個橫向合併（跨 ≥ 2 欄、只占 1 列）覆蓋題號欄；
     - 空白列：該列沒有任何內容；
     - 位於題號格縱向合併範圍內的列，不論是否空白都屬於該題。
  4. **涵蓋範圍**：題號格起始列到下一個題號格起始列的前一列；最後一題到該工作表最後一列（R6）。
  5. **作答格**：範圍內每一列（排除分隔列與空白列），取作答欄的儲存格：
     - 不在任何合併中 → 作答格，位置為該儲存格；
     - 為某合併的左上角 → 作答格，位置為左上角；若該合併的列範圍超出本題範圍 → 「作答格跨越兩題」；
     - 被某合併覆蓋但不是左上角：若合併起點在作答欄（縱向延續）→ 略過（已計入）；若合併起點在作答欄左側（例如題目敘述橫向合併蓋過作答欄）→ 不是作答格。
     - **（[由 005 修訂](../005-export-and-restart/contracts/changes-to-002.md)）** 上述「作答欄的儲存格」改為「目標欄的儲存格」：作答欄範圍＝表頭合併範圍（沒合併＝單欄，備援辨識也是單欄），結束欄記在 `SheetLayout.answer_end_column`；
       每列先決定目標欄：範圍最左格屬於合併 → 目標欄＝最左欄（取左上角，與上面三條相同）；最左格是小題標號（括號包住的數字、英文字母或中文數字）且範圍右側還有格 → 目標欄＝最左欄＋1，標號保留；其他 → 最左欄。
       只看最左格是否為標號、不看右格內容，寫回後重新解析結果不變。敘述的縱向合併跨列（003）也改用目標欄計算。
  6. 檢查：每題至少一個作答格；題號數值不重複（整份試算表）；題數 ≤ 200；全部工作表都沒有題號 → `NO_QUESTIONS_FOUND`。
     其餘問題全部收集後一次以 `CONTENT_MISMATCH` 拋出，`details` 逐條列出「工作表!儲存格：原因」。
- **Rationale**: 對兩份範本實測結果與 spec User Story 1 情境 3、4 完全一致（題組版 4 題 6 格、單題版 6 題 6 格），
  且不依賴任何固定的列、欄或工作表名稱（原則 IV）。

## R10. 匯入流程、鎖與「匯入進行中」旗標

- **Decision**: `GuidedNotesImportService.import_from(source)`：
  1. 若 `_import_in_progress` 為 True → `IMPORT_IN_PROGRESS`；否則**在第一個 `await` 之前**設為 True（單一事件迴圈中不會被插隊）。
  2. `try:` 前置檢查階段（不持鎖，非準備中 → `PHASE_LOCKED`）→ 金鑰（`KEY_NOT_CONFIGURED`）→ `SpreadsheetRef.parse` →
     `to_thread(gateway.fetch_snapshot)` → `to_thread(gateway.ensure_editable)` → `parse(snapshot)` →
     `async with state.activity_lock:` 再次確認準備中後 `question_bank.replace(import)` → 釋放鎖 → `broadcaster.broadcast_questions_updated(summary)`。
  3. `finally:` 無條件把旗標設回 False——涵蓋成功、`ImportError`、非預期例外（例如假版拋出 `RuntimeError`）與工作被取消。
- **測試**（使用者要求）：`test_import_in_progress_flag.py` 參數化三種結束情況（成功、預期錯誤 `NO_QUESTIONS_FOUND`、非預期 `RuntimeError`），
  每種結束後立刻再送一次匯入並斷言**不會**得到 `IMPORT_IN_PROGRESS`；另以 `gate` 讓第一次匯入停在讀取中，斷言第二次立即得到
  `IMPORT_IN_PROGRESS`、第一次完成後題庫只反映第一次的結果。非預期例外由 API 轉成 500，且旗標已解除。
- **Rationale**: 讀取期間不持鎖，開啟搶答不會被網路延遲卡住；最後的取代與「準備中」確認在同一把 `activity_lock` 內，滿足 FR-003。

## R11. 題庫與子功能 1 的整合

- **Decision**:
  - `QuestionBank` 實作 `QuestionCountProvider`，`get_question_count()` 回傳**題號數**；`AppState.question_count_provider` 直接指向 `question_bank`。
  - 移除 `config.VIBE_DEV_QUESTION_COUNT`、`read_dev_question_count()`、`ZeroQuestionCountProvider`、`FixedQuestionCountProvider`、
    `build_question_count_provider()`（FR-022）；`question_count.py` 只保留 Protocol。
  - 子功能 1 既有測試的 `set_question_count(n)` fixture 改為把一份 n 題的假 `GuidedNotesImport` 放進 `QuestionBank`，測試行為不變。
  - README 刪除 `VIBE_DEV_QUESTION_COUNT` 一節；子功能 1 的 quickstart、manual-verification 中相關段落加註「已由子功能 2 取代，請改為先匯入題目」。
- **Rationale**: 開啟搶答的檢查程式（`ActivityPhaseManager`）不需修改，符合類別圖「經 QuestionCountProvider 介面」。

## R12. 前端

- **Decision**:
  - 新增 `frontend/src/features/question-import/QuestionImportPanel.tsx`，放在 `TeacherConsole` 中（組件圖「題目匯入畫面 (SF2)」）：
    服務帳戶 email ＋「複製」（`navigator.clipboard.writeText`，失敗時選取文字讓老師手動複製）、連結輸入框、「匯入」按鈕
    （送出中、未設定金鑰、非準備中時停用）、錯誤訊息（含 `details` 清單與 email）、成功摘要（題號＋作答格數）與預設收合的
    `<details>`「辨識細節」（各題作答格位置、各工作表的表頭列／題號欄／作答欄／辨識方式）。
  - 進入控制台時 `GET /api/questions/import-status` 取得 email 與目前題庫；`PhaseSyncClient` 新增分派 `questions_updated`，
    `SessionProvider` 新增 `questions` 狀態，讓其他老師分頁 2 秒內更新（FR-020）。學生端不處理此訊息。
  - 仍不使用 Cookie 與瀏覽器儲存（子功能 1 的 `noBrowserStorage` 測試延伸涵蓋匯入流程）。
- **Rationale**: 沿用子功能 1 的資料夾結構與同步機制，只新增一個 feature 資料夾。

## R13. 人工驗證用的 Google 試算表

- **Decision**: 人工驗證需三份**原生 Google 試算表**：兩份範本（把 `samples/*.xlsx` 上傳後以「檔案 → 另存為 Google 試算表」轉換）與一份
  「格式變化」測試表單（作答欄在 E 欄、表頭文字為「題次／答案」、題號為 `Q1`、表頭在第 2 列）。格式變化表單由實作階段以腳本產生
  `samples/軟工期末專案_格式變化_測試.xlsx`（同樣無個資），再依相同方式轉換。另保留一份「未轉換的 .xlsx」用來驗證 `NOT_A_SPREADSHEET`。
- **Rationale**: 對應 SC-001、SC-002 與 User Story 2 情境 3；README 依使用者要求註明「連結必須是原生 Google 試算表」。
