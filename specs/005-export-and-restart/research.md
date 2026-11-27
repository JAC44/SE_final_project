# Research: 子功能 5 — 結果匯出與重新開始

既有程式依據：`backend/app/state.py`（`activity_lock` 是唯一的鎖）、`services/phase_manager.py`（鎖內轉換、轉換後掛鉤、推送 view）、
`services/view_projector.py`、`services/broadcaster.py`（`AnswerBroadcaster.push_views`）、`services/guided_notes_import.py`（「匯入進行中」旗標、鎖外讀 Google）、
`integrations/sheets_gateway.py`（Protocol）、`integrations/google_sheets.py`、`integrations/service_account.py`（`SCOPES` 已含 `spreadsheets` 讀寫範圍）、
`tests/fakes/fake_sheets_gateway.py`。

---

## R1. 鎖與「寫回進行中」旗標

**決定**：
- 沿用 `AppState.activity_lock`，不新增鎖。
- 寫回（`WritebackService.execute`）分三段：
  1. **開始（持鎖，短暫）**：確認階段為「結果已公布」→ 確認 `export_state.writeback_in_progress` 為 False（否則 `WRITEBACK_IN_PROGRESS`）→ 由確認結果與題庫建立不可變的寫回計畫（試算表 ID、每格位置與答案、匯入時版面）→ 設 `writeback_in_progress = True` → 推送老師 view（顯示「寫回中」）。
  2. **與 Google 連線（不持鎖）**：在執行緒中依序 `ensure_editable` → `fetch_snapshot` → 重新辨識並比對版面 → `write_values`。
  3. **結束（持鎖，短暫）**：記錄 `last_writeback`、設 `writeback_in_progress = False`、推送老師 view。第 2 段任何例外都在 `finally` 進入第 3 段，旗標一定會被清除。
- 重新開始在鎖內檢查 `writeback_in_progress` 與 `import_service.import_in_progress`，任一為 True 即拒絕（`RESTART_BLOCKED`）。
- 匯出 CSV 只讀資料：在鎖內取一份確認結果的快照後於鎖外組 CSV，可與其他匯出、寫回並行。

**理由**：與子功能 2 的匯入相同模式（clarify Q3）：Google 呼叫可能數秒，若持鎖會讓階段切換、組別管理、判定等全部等待。
旗標在鎖內設定與清除，因此「重新開始」與「寫回開始」不可能交錯（FR-025）；寫回第 2 段期間階段只可能是「結果已公布」（離開它的唯一方式是重新開始，而重新開始會被旗標擋下），所以寫回計畫不會過時。

**其他做法**：整段持鎖（簡單，但阻擋其他操作數秒）；另設寫回鎖（仍需與 `activity_lock` 協調，易死結）。皆否決。

## R2. 寫入 API 與純文字

**決定**：
- `SheetsGateway` Protocol 新增 `write_values(ref, writes: list[CellWrite]) -> None`，真實版以 Sheets API v4 `spreadsheets.values.batchUpdate` 一次送出全部儲存格：`valueInputOption = "RAW"`、每個 `ValueRange` 的 `range` 為 `'工作表'!A1`（工作表名稱以單引號包住、內部單引號重複）、`values = [[text]]`。
- `RAW` 讓 Google 不解析輸入：`=SUM(...)`、`001`、`1/2`、`TRUE`、`3.0` 都以字串保存（FR-013）；換行原樣保存。
- 合併儲存格寫入匯入時記錄的左上角（`AnswerCell.cell`），不修改合併與格式（FR-014）。
- 授權範圍不變：`service_account.SCOPES` 已含 `https://www.googleapis.com/auth/spreadsheets`（子功能 2 為寫回預留），不需新增憑證或範圍（FR-020）。

**理由**：`batchUpdate` 一次請求完成全部寫入，Google 在回應錯誤（權限、找不到、請求格式）時不套用任何變更，最接近「全部寫入或全部不寫」（clarify Q1）。

**其他做法**：逐格 `values.update`（失敗時部分寫入的機率高、請求數多）；`USER_ENTERED`（會把 `=` 開頭當公式、`001` 變數字）。皆否決。

## R3. 寫入結果不明時的判定

**決定**：
- `write_values` 收到 HTTP 錯誤回應 → 視為「未寫入任何儲存格」，轉成對應錯誤（權限、找不到、暫時無法連線）。
- 收到連線類例外（逾時、連線中斷，請求可能已送達）→ 拋出 `WriteOutcomeUnknown`。服務接著**嘗試一次重新讀取**目標儲存格（`fetch_snapshot`），逐格比對：目前顯示文字等於要寫入的答案 → 「已確認寫入」，否則 → 「未寫入或未確認」，結果狀態為 `INTERRUPTED`。
- 若重新讀取也失敗，全部列為「未確認」，訊息提示稍後再寫回一次。
- 不自動還原（clarify Q1）；再次寫回寫入相同內容，是冪等的。

**理由**：老師最需要知道的是「哪些格現在是對的」。重讀比對能把「結果不明」轉成具體清單；寫入相同內容可重複，修正方式就是再按一次寫回。

## R4. 版面比對

**決定**（clarify Q2、FR-012）：寫入前以 `GuidedNotesParser.parse(重新讀取的快照)` 重新辨識，與匯入時的 `GuidedNotesImport` 逐題比對（以題目順序對應）：

| 比對項目 | 不符時的原因文字 |
|----------|------------------|
| 題目所在工作表存在 | 工作表不存在 |
| 題數相同、依順序的題號文字相同 | 題目消失／多出題目／題號不同 |
| 題號格位置相同 | 題號位置改變 |
| 作答格數量相同 | 作答格數量改變 |
| 每個作答格的位置與題內順序相同 | 作答格位置改變 |

不比對：作答格內容、題目敘述、格式、沒有產生題目的工作表。解析失敗（例如找不到題號）視為全部題目不符。任一題不符 → `FAILED` ＋ `LAYOUT_CHANGED`，附不符清單，不寫入任何儲存格。

**理由**：只要上述項目相同，匯入時記錄的作答格位置就仍指向同一題的同一格，寫入不會錯位；內容與敘述改變（例如上課中學生在講義上寫字）不影響位置。

## R5. FakeSheetsGateway 擴充

**決定**：`tests/fakes/fake_sheets_gateway.py` 改為可變狀態並新增：
- `write_values()`：以 `threading.Lock` 保護，先驗證所有目標工作表存在，再**一次套用**全部寫入（模擬批次原子性）；寫入的值一律為字串（模擬 RAW）。
- 失敗模式（測試可設定，一次性或持續）：`deny_edit`（`ensure_editable` 拋 `EDIT_PERMISSION_REQUIRED`）、`missing`（`SPREADSHEET_NOT_FOUND`）、`unavailable`（`SHEETS_UNAVAILABLE`）、
  `interrupt_before_apply`（拋 `WriteOutcomeUnknown`，未套用）、`interrupt_after_apply`（先套用再拋 `WriteOutcomeUnknown`）、`fail_reread`（重讀時拋 `SHEETS_UNAVAILABLE`）。
- 版面變更輔助：`insert_rows(sheet, at, n)`、`set_cell(sheet, a1, value)`、`delete_sheet(name)`，供測試在匯入後改動版面。
- `writes_log`：記錄所有寫入請求（用來斷言「未寫入任何儲存格」與寫入位置）。

**理由**：自動測試不連網（constitution X），但要能重現作業驗收會測的失敗情況。

## R6. CSV 格式與防公式注入

**決定**（clarify Q5、FR-003～FR-009）：
- 模組 `backend/app/services/csv_export.py` 提供純函式：`build_rows(...) -> list[ExportRow]`、`guard_formula(value) -> str`、`to_csv_bytes(rows) -> bytes`。
- `guard_formula`：值以半形 `=`、`+`、`-`、`@`、`\t`、`\r`、`\n` 開頭時前置 `'`；套用到題號、組別、答案、本題判定；作答格序號、搶答順位為程式產生的整數，不需處理；「是否勝出」為固定的「是／否」。
- 引號處理：Python 標準 `csv` 模組，`quoting=csv.QUOTE_MINIMAL`、`lineterminator="\r\n"`（含逗號、雙引號、CR、LF 的欄位自動加雙引號，內部雙引號重複）。順序為先 `guard_formula` 再交給 `csv`。
- 編碼：`"﻿"` ＋ 內容，以 UTF-8 編碼成位元組。
- **Excel 型別防護**（[由 005 修訂](./contracts/csv-format.md)，人工驗證發現）：新增 `guard_excel_text(value)` 與 `guard_answer(value)`（先 `guard_formula`，若已被處理就直接回傳，否則套用 `guard_excel_text`）；`to_csv_bytes` 只對答案欄呼叫 `guard_answer`，其他欄位仍只用 `guard_formula`。規則為去除前後空白後整串符合五類之一（前導零整數、超過 15 位純數字、`/` 或 `-` 連接的數字、`:` 連接的數字、科學記號）就在原值前加 `'`。
- **防注入只在 CSV 路徑**：寫回路徑不呼叫 `guard_formula`、`guard_answer`，以 RAW 寫入原文（R2）。兩條路徑各自有測試，並有一個測試確認寫回的值不含前置單引號。

## R7. 檔名與下載

**決定**（clarify Q4、FR-009）：
- 檔名 `搶答結果_YYYYMMDD-HHmmss.csv`，時間為伺服器本機時間（`datetime.now().astimezone()`）。
- 回應標頭：`Content-Type: text/csv; charset=utf-8`、
  `Content-Disposition: attachment; filename="quiz-results_YYYYMMDD-HHmmss.csv"; filename*=UTF-8''%E6%90%B6%E7%AD%94%E7%B5%90%E6%9E%9C_YYYYMMDD-HHmmss.csv`（RFC 6266／5987：支援 `filename*` 的瀏覽器使用中文檔名，否則使用英數備援）；
  另設 `Cache-Control: no-store`。
- 前端：因身分以 `Authorization: Bearer` 傳遞（不使用 Cookie），以 `fetch` 下載為 Blob，從 `Content-Disposition` 解析檔名（優先 `filename*`），用暫時的 `<a download>` 觸發儲存；不使用 localStorage。

## R8. 重新開始的原子性

**決定**：
- 轉換表新增兩條：`restart_from_ended: ENDED → PREPARING`、`restart_from_published: RESULT_PUBLISHED → PREPARING`；`PREPARING`、`ANSWERING` 沒有重新開始轉換，因此一律拒絕。
- `RestartService.restart()` 在**一次** `async with activity_lock` 內：
  1. 階段不是「已結束／結果已公布」→ `RESTART_NOT_ALLOWED`（附 `phase`）；
  2. 匯入或寫回進行中 → `RESTART_BLOCKED`；
  3. `question_bank.clear()`（題目與匯入來源：試算表 ID、版面）、`submission_book.clear()`（提交與順位，序號歸零）、`decision_book.clear()`（判定與標記，解除鎖定）、`export_state.clear()`（匯出紀錄）；
  4. `activity.transition_to(PREPARING)`；
  5. 推送：`phase_changed`（全部）→ `questions_updated`（`summary: null`，只送老師）→ `push_views(all_sessions)`（全部；學生 view 為準備中、沒有題目）。
- **不動**：`group_registry`（組別清單與名稱）、`session_registry`（老師與學生身分、token、所屬組別、WebSocket 連線）。
- 步驟 3、4 之間沒有 `await`，不會被其他協程看到半清空的狀態。

**理由**：沿用子功能 3＋4「轉換＋掛鉤＋推送都在鎖內」的模式；兩個老師分頁同時重新開始時，第二個進入鎖時階段已是「準備中」→ `RESTART_NOT_ALLOWED`。

## R9. 錯誤代碼

**決定**：新增於 `backend/app/errors.py` 的 `ERROR_TABLE`（訊息原文見 `contracts/http-api.md`）：
`RESULT_NOT_PUBLISHED`、`WRITEBACK_IN_PROGRESS`、`NOTHING_TO_WRITE`、`RESTART_NOT_ALLOWED`、`RESTART_BLOCKED`，以及 500 `WRITEBACK_INTERNAL_ERROR`（寫回第二段的非預期例外；同時記錄為結果不明的 `WritebackResult`、清除旗標並推送老師）。
寫回執行中由 Google 造成的失敗（金鑰未設定、找不到、沒有權限、需要編輯權限、版面改變、無法連線、中斷）**不以 HTTP 錯誤回傳**，而是 `200` ＋ `WritebackResult`（`status = FAILED / INTERRUPTED`、`errorCode`），
並同樣推送給所有老師分頁（FR-019）。錯誤代碼沿用子功能 2 的 `ImportErrorCode` 名稱（`KEY_NOT_CONFIGURED`、`SPREADSHEET_NOT_FOUND`、`NO_ACCESS`、`EDIT_PERMISSION_REQUIRED`、`SHEETS_UNAVAILABLE`），新增 `LAYOUT_CHANGED`、`WRITE_INTERRUPTED`。

**理由**：寫回一旦開始，結果需要被記錄並同步給所有老師分頁，以統一的結果物件表示最容易一致；開始前就被拒絕的情況（未公布、進行中、沒有要寫的）才用 HTTP 錯誤。

## R10. 推送與 view

**決定**：
- 老師在「結果已公布」的 view（`ViewProjector._teacher_view`）新增 `export` 區塊：`csvExportedAt`、`writeback: { inProgress, last }`；學生 view 不含任何匯出或寫回資訊。
- 寫回開始與結束時 `push_views(teachers)`；匯出 CSV 後記錄 `csvExportedAt` 並 `push_views(teachers)`。
- 重新開始見 R8；`snapshot` 與 `GET /api/view` 自動反映（同一個投影函式）。

## R11. 會被修訂的既有規定與測試

**決定**：

| # | 檔案與位置 | 原內容 | 修訂 |
|---|------------|--------|------|
| D1 | `specs/001-login-group-phase-sync/spec.md` Clarifications（不提供重新開始）、FR-013、Assumptions | 「結果已公布」為終止階段、重新開始須重啟系統 | 標註「由 005 修訂」，連到本 spec |
| D2 | `specs/001-login-group-phase-sync/data-model.md` 階段表 | `RESULT_PUBLISHED`：終止，無出邊 | 標註「由 005 修訂」：可重新開始回到準備中 |
| D3 | `specs/001-login-group-phase-sync/research.md` 轉換表段落 | 「結果已公布」沒有出邊 | 標註「由 005 修訂」 |
| D4 | `specs/004-answering-and-results/spec.md` Edge Cases「公布後」 | 不提供重新開始 | 標註「由 005 修訂」 |
| D5 | `specs/004-answering-and-results/plan.md` Constraints、`research.md` R9、`data-model.md` 狀態圖 | 「結果已公布」為終止 | 標註「由 005 修訂」 |
| D6 | `specs/002-guided-notes-import/contracts/websocket.md` `questions_updated` | `summary` 一定是 ImportSummary | 標註「由 005 修訂」：重新開始時 `summary` 為 `null` |
| T1 | `backend/tests/unit/test_phase.py::test_only_three_transitions` | 轉換表恰為 3 條 | 改名 `test_transition_table`，斷言恰為 5 條（新增 2 條重新開始），仍為完全相等 |
| T2 | `backend/tests/unit/test_phase.py::test_result_published_is_terminal` | 「結果已公布」沒有任何出邊 | 改名 `test_result_published_only_restarts_to_preparing`：唯一出邊為 `PREPARING`；並新增「準備中、搶答中不能直接回到準備中」 |

其餘既有測試（含 `test_phase_manager.py::test_publish_result_only_from_ended_then_terminal`：只呼叫開啟、結束、公布三個動作，仍全部被拒）不需修改，必須全部通過。
`frontend` 既有測試預期不需修改（新按鈕放在新的面板，不改 `PhaseControls`）；若實作時發現需要修改，須補列於此表。

## R12. 相依套件

**決定**：不新增相依套件。CSV 用 Python 標準 `csv`；Google 呼叫沿用 `google-api-python-client`；前端下載用瀏覽器內建 `fetch`、`Blob`。
