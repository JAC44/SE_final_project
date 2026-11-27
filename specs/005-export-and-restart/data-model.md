# Data Model: 子功能 5 — 結果匯出與重新開始

沿用子功能 1（`Activity`、`ActivityPhase`、`ClientSession`、`Group`）、子功能 2（`SpreadsheetRef`、`SpreadsheetSnapshot`、`GuidedNotesImport`、`Question`、`AnswerCell`、`SheetLayout`、`QuestionBank`）、
子功能 3＋4（`Submission`、`Answer`、`ResultDecision`、`ConfirmedResult`、`SubmissionBook`、`ResultDecisionBook`）。本文件只列**新增**與**修改**。全部只存在執行期記憶體。

## 階段轉換（修改：由 005 修訂）

| 動作 | 來源 | 目標 | 說明 |
|------|------|------|------|
| `open_answering` | 準備中 | 搶答中 | 不變（需題數 > 0） |
| `end_answering` | 搶答中 | 已結束 | 不變 |
| `publish_result` | 已結束 | 結果已公布 | 不變 |
| `restart_from_ended` | 已結束 | 準備中 | **新增** |
| `restart_from_published` | 結果已公布 | 準備中 | **新增**；「結果已公布」不再是終止階段 |

準備中、搶答中沒有重新開始的轉換 → `RESTART_NOT_ALLOWED`。

## CSV 匯出

### ExportRow（新增，不可變）

| 欄位 | CSV 欄名 | 型別 | 規則 |
|------|----------|------|------|
| `question_number` | 題號 | `str` | 題庫中的顯示寫法 |
| `group_code` | 組別 | `str \| None` | 無人送出的題目為空 |
| `cell_index` | 作答格序號 | `int \| None` | 從 1 起；無人送出為空 |
| `answer` | 答案 | `str \| None` | 送出的原文（已正規化）；無人送出為空 |
| `rank` | 搶答順位 | `int \| None` | 從 1 起；無人送出為空 |
| `is_winner` | 是否勝出 | `bool` | 輸出「是」／「否」；該列組別為判定勝出組時為「是」 |
| `question_decision` | 本題判定 | `str` | 勝出組代碼或「無人答對」 |

列的來源與順序：依題目順序；同題依 `rank`；同組依 `cell_index`。只列有送出的組；該題沒有任何提交時輸出 1 列。

### 輸出規則（research R6、R7）

| 項目 | 規則 |
|------|------|
| 編碼 | UTF-8，檔首 BOM（`EF BB BF`） |
| 換行 | 列與列之間 `\r\n`；欄位內的換行保留 |
| 引號 | 含逗號、雙引號、CR、LF 的欄位以雙引號包住，內部 `"` → `""` |
| 防公式注入 | 題號、組別、答案、本題判定的值以 `=` `+` `-` `@` Tab CR LF（半形）開頭 → 前置 `'`；無數字例外；全形不處理；先防注入、再引號 |
| Excel 型別防護（[由 005 修訂](./contracts/csv-format.md)） | 只套用答案欄：去除前後空白後整串為前導零整數、超過 15 位純數字、`/` 或 `-` 連接的數字、`:` 連接的數字、科學記號 → 前置 `'`；已被防公式注入處理者不重複；只在 CSV，寫回維持 RAW |
| 檔名 | `搶答結果_YYYYMMDD-HHmmss.csv`；英數備援 `quiz-results_YYYYMMDD-HHmmss.csv`；伺服器本機時間 |

## 寫回

### CellWrite（新增，不可變）

| 欄位 | 型別 | 規則 |
|------|------|------|
| `sheet_name` | `str` | 匯入時記錄的工作表名稱 |
| `cell` | `str` | 匯入時記錄的作答格（合併為左上角，A1 表示法） |
| `text` | `str` | 勝出答案原文；**不加**防注入單引號；以 RAW 寫入 |

### WritebackCell（新增，寫回計畫的一格）

`question_number`、`cell_index`（從 1 起）、`sheet_name`、`cell`、`answer`、`current_text: str | None`（`preparePlan` 讀到的目前內容；非空即「將被覆蓋」）。

### WritebackPlan（新增）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `spreadsheet_title` | `str` | 匯入時的試算表名稱 |
| `cells` | `list[WritebackCell]` | 依題目順序、題內順序 |
| `skipped_questions` | `list[str]` | 判定為「無人答對」的題號（不寫入） |
| `question_count`、`cell_count`、`overwrite_count` | `int` | 摘要 |
| `last_written_at` | `datetime \| None` | 本場上一次成功寫回的時間（「已於 hh:mm 寫回過」） |

`cells` 為空時，執行寫回回 `NOTHING_TO_WRITE`。

### LayoutMismatch（新增）

`question_number: str`、`reason: str`（工作表不存在／題目消失／多出題目／題號不同／題號位置改變／作答格數量改變／作答格位置改變／無法辨識題號）。

### WritebackStatus（新增，Enum）

`SUCCEEDED`（全部寫入）、`FAILED`（未寫入任何儲存格）、`INTERRUPTED`（結果不明，附清單）。

### WritebackResult（新增，不可變）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `finished_at` | `datetime` | |
| `status` | `WritebackStatus` | |
| `question_count`、`cell_count` | `int` | 計畫中的題數與格數 |
| `written_cells` | `list[str]` | `工作表!儲存格`；SUCCEEDED 時等於全部；INTERRUPTED 時為重讀確認相同者 |
| `unwritten_cells` | `list[str]` | FAILED 時等於全部；INTERRUPTED 時為未確認者 |
| `error_code` | `str \| None` | `KEY_NOT_CONFIGURED`、`SPREADSHEET_NOT_FOUND`、`NO_ACCESS`、`EDIT_PERMISSION_REQUIRED`、`LAYOUT_CHANGED`、`SHEETS_UNAVAILABLE`、`WRITE_INTERRUPTED`、`WRITEBACK_INTERNAL_ERROR`（非預期例外：`status = INTERRUPTED`、`written_cells = []`、`unwritten_cells` 為全部） |
| `message` | `str \| None` | 固定訊息原文（contracts/http-api.md），不含金鑰、路徑或 Google 原始錯誤 |
| `service_account_email` | `str \| None` | 只在 `EDIT_PERMISSION_REQUIRED`、`NO_ACCESS` 時提供 |
| `mismatches` | `list[LayoutMismatch]` | 只在 `LAYOUT_CHANGED` |

不變式：`SUCCEEDED` ⇒ `unwritten_cells == []`；`FAILED` ⇒ `written_cells == []`。

### WriteOutcomeUnknown（新增，例外）

`write_values` 遇到連線類例外（請求可能已送達）時拋出；服務據此重讀並產生 `INTERRUPTED`（research R3）。

## ActivityExportState（新增，掛在 `AppState.export_state`）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `csv_exported_at` | `datetime \| None` | 本場最後一次匯出 CSV 的時間；在持鎖取得確認結果快照時記錄 |
| `writeback_in_progress` | `bool` | 只在持有 `activity_lock` 時設定或清除（research R1） |
| `last_writeback` | `WritebackResult \| None` | 本場最後一次寫回結果 |
| `last_success_at` | `datetime \| None` | 本場最後一次 SUCCEEDED 的時間 |

`clear()`：全部回到初始值（重新開始時呼叫；`writeback_in_progress` 為 True 時重新開始已被拒絕，不會清到進行中的寫回）。

## 既有物件的修改

| 物件 | 修改 |
|------|------|
| `QuestionBank` | 新增 `clear()`：清除目前匯入（題目、試算表 ID、版面） |
| `SubmissionBook` | 新增 `clear()`：清除所有提交，`next_seq` 回到 1 |
| `ResultDecisionBook` | 新增 `clear()`：清除所有判定並解除 `_locked` |
| `TRANSITIONS`（`domain/phase.py`） | 新增 `restart_from_ended`、`restart_from_published` |
| `ActivityPhaseManager` | 新增 `restart_transition()`，由 `RestartService` 在鎖內呼叫的轉換邏輯（不另外取鎖；無對應轉換 → `RESTART_NOT_ALLOWED`） |
| `SheetsGateway` Protocol | 新增 `write_values(ref, writes)`；`FakeSheetsGateway` 同步擴充（research R5） |
| `ViewProjector` | 老師 RESULT_PUBLISHED view 在**有匯出或寫回紀錄、或寫回進行中**時才新增 `export` 區塊；三者皆無時省略該鍵，缺少視為預設值（`csvExportedAt = null`、`writeback = {inProgress: false, last: null}`）（contracts/websocket.md） |
| `PhaseBroadcaster` | 新增 `broadcast_questions_cleared()`：送老師 `questions_updated` 且 `summary: null` |

**不變**：`GroupRegistry`（組別清單與名稱）、`SessionRegistry`（老師與學生身分、token、所屬組別、連線）。

## 重新開始前後

| 資料 | 重新開始後 |
|------|------------|
| 活動階段 | 準備中 |
| 題庫（題目、試算表 ID、版面） | 清空 |
| 提交、順位、序號 | 清空（序號回到 1） |
| 判定與標記 | 清空、解除鎖定 |
| 匯出紀錄（CSV 時間、寫回結果） | 清空 |
| 組別清單與名稱 | 不變 |
| 老師身分 | 不變 |
| 學生身分、token、所屬組別、連線 | 不變 |
