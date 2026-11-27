# Data Model: 子功能 2 — 老師匯入 Guided Notes 題目

**Date**: 2026-11-23 | **Blueprint**: [`diagrams/sf2-class.puml`](../../diagrams/sf2-class.puml)

所有資料只存在後端記憶體（`AppState`），系統重啟即清空。類別名稱與類別圖一致，欄位以 Python 型別表示。
沿用子功能 1 的 `AppState`、`ActivityPhaseManager`、`PhaseBroadcaster`、`QuestionCountProvider`（見 `specs/001-login-group-phase-sync/data-model.md`）。

## 讀取端（Google Sheets → 快照）

### SpreadsheetRef

| 欄位 | 型別 | 說明 |
|------|------|------|
| `spreadsheet_id` | `str` | 由連結或 ID 解析，格式 `[A-Za-z0-9_-]{20,}` |

- `SpreadsheetRef.parse(source)`：去除前後空白後
  - 符合 `https://docs.google.com/spreadsheets/d/<ID>/...`（含 `/edit`、`#gid=`、查詢參數、`/u/0/`）→ 取 `<ID>`；
  - 符合 `https://drive.google.com/open?id=<ID>` 或 `https://drive.google.com/file/d/<ID>/...` → 取 `<ID>`（若實際不是試算表，之後由 R2 判定 `NOT_A_SPREADSHEET`）；
  - 整串只有 `[A-Za-z0-9_-]{20,}` → 視為 ID；
  - 其餘 → `INVALID_LINK`。

### SpreadsheetSnapshot／SheetGrid／GridRange（與 Sheets API 回應一致，research R6）

| 類別 | 欄位 | 型別 | 說明 |
|------|------|------|------|
| `SpreadsheetSnapshot` | `spreadsheet_id` | `str` | |
| | `title` | `str` | 試算表名稱 |
| | `sheets` | `list[SheetGrid]` | 依工作表順序 |
| `SheetGrid` | `name` | `str` | 工作表名稱 |
| | `index` | `int` | 工作表順序（0 起算） |
| | `values` | `list[list[str \| int \| float]]` | 不規則二維陣列：每列尾端空白省略；中間空白列為 `[]`；尾端空白列整列省略 |
| | `merges` | `list[GridRange]` | 合併範圍 |
| `GridRange` | `start_row`、`end_row`、`start_col`、`end_col` | `int` | **0 起算、結束不含**（對應 `startRowIndex` 等） |

- `SheetGrid.cell(r, c) -> str`：超出 `values` 範圍回 `""`；回傳 `normalize_cell()` 後的字串。
- `SheetGrid.text(r, c) -> str`（[由 003 修訂](../003-question-descriptions/contracts/changes-to-002.md)）：給題目敘述用的顯示文字，不做 NFKC，`\r\n`／`\r` → `\n`。
- `SheetGrid.merge_at(r, c) -> GridRange | None`：查詢覆蓋 (r, c) 的合併範圍。
- `SheetGrid.last_row`：`max(len(values), max(m.end_row for m in merges))`。
- `normalize_cell(v)`：`None` → `""`；`int` → `str(v)`；整數值的 `float`（`1.0`）→ `"1"`；其他數字 → `str(v)`；字串 → NFKC 後去除前後空白。
- `to_a1(r, c)`：0 起算的列欄 → A1（`(4, 6)` → `G5`）。

### ServiceAccountConfig

| 欄位 | 型別 | 說明 |
|------|------|------|
| `configured` | `bool` | 憑證是否成功載入 |
| `email` | `str \| None` | `client_email`；可公開顯示 |
| `problem` | `str \| None` | 未設定原因：`未設定環境變數 GOOGLE_APPLICATION_CREDENTIALS`／`金鑰檔不存在`／`不是有效的服務帳戶金鑰` |
| `credentials` | 私有 | google-auth 憑證物件；**不得**序列化、記錄或出現在任何回應中 |

- `from_env(env=os.environ)`：讀取 `GOOGLE_APPLICATION_CREDENTIALS`，以 scopes `spreadsheets` ＋ `drive.metadata.readonly` 載入（research R2、R5）。
- `__repr__` 只顯示 `configured` 與 `email`。

## 辨識結果

### ParseResult（`GuidedNotesParser.parse()` 的回傳值）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `questions` | `list[Question]` | 1～200 題，依出現順序 |
| `layouts` | `list[SheetLayout]` | 有題目的工作表版面 |

解析失敗時不回傳 `ParseResult`，而是拋出 `ImportError`（`NO_QUESTIONS_FOUND` 或 `CONTENT_MISMATCH`）。

### SheetLayout

| 欄位 | 型別 | 說明 |
|------|------|------|
| `sheet_name` | `str` | |
| `header_row` | `int \| None` | 表頭列（0 起算）；備援時為 `None` |
| `number_column` | `int` | 題號欄（0 起算） |
| `answer_column` | `int` | 作答欄（0 起算），必須在題號欄右側 |
| `detected_by` | `"HEADER" \| "FALLBACK"` | |
| `description_column` | `int \| None` | 敘述欄（0 起算），預設 `None`（[由 003 修訂](../003-question-descriptions/contracts/changes-to-002.md)） |
| `answer_end_column` | `int \| None` | 作答欄範圍的結束欄（0 起算、不含）：表頭合併 `G4:H4` → `8`；表頭沒合併或備援辨識 → `answer_column + 1`（單欄）。解析器一律填入，直接建構 `SheetLayout` 而沒給時預設 `None`，視為單欄。只在內部使用，API 的 `answerColumn` 仍是範圍最左欄（[由 005 修訂](../005-export-and-restart/contracts/changes-to-002.md)） |

### Question

| 欄位 | 型別 | 說明 |
|------|------|------|
| `number` | `str` | 題號的顯示寫法（`normalize_cell` 後，例如 `1`、`Q1`、`第一題`） |
| `number_value` | `int` | 題號數值，用於唯一性檢查（`Q1`、`第一題` 皆為 1） |
| `order` | `int` | 在整份試算表中的出現順序（1 起算） |
| `sheet_name` | `str` | 題號格所在工作表 |
| `number_cell` | `str` | 題號格位置（A1，合併取左上角），例如 `B5` |
| `answer_cells` | `list[AnswerCell]` | 至少 1 個，依題內順序 |

### AnswerCell

| 欄位 | 型別 | 說明 |
|------|------|------|
| `sheet_name` | `str` | |
| `cell` | `str` | A1，合併儲存格取左上角（`G11:H11` → `G11`）；最左格是小題標號且右側還有格時為標號右邊緊鄰的格（`G5`＝`（1）` → `H5`）（[由 005 修訂](../005-export-and-restart/contracts/changes-to-002.md)） |
| `sub_index` | `int` | 題內順序，1 起算 |
| `description` | `str` | 題目敘述（純文字，最多 500 字，可為 `""`）（[由 003 修訂](../003-question-descriptions/contracts/changes-to-002.md)） |
| `description_truncated` | `bool` | 原文超過 500 字時為 `True`（[由 003 修訂](../003-question-descriptions/contracts/changes-to-002.md)） |

### GuidedNotesImport

| 欄位 | 型別 | 說明 |
|------|------|------|
| `spreadsheet_id` | `str` | 子功能 5 寫回用 |
| `title` | `str` | |
| `questions` | `list[Question]` | 1～200 題 |
| `layouts` | `list[SheetLayout]` | 有題目的工作表 |
| `imported_at` | `datetime` | 伺服器 UTC 時間（原則 III） |

### ImportSummary（給老師畫面；只送老師）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `title` | `str` | |
| `question_count` | `int` | 題號數 |
| `answer_cell_count` | `int` | 作答格總數 |
| `questions` | `list[{number, answer_cells: list[str]}]` | `answer_cells` 為 `工作表!儲存格`，依題內順序；另新增 `answer_cell_details: list[{cell, description, description_truncated}]`（[由 003 修訂](../003-question-descriptions/contracts/changes-to-002.md)） |
| `layouts` | `list[SheetLayout]` | 辨識細節用；另新增 `description_column`（欄字母或 `None`）（[由 003 修訂](../003-question-descriptions/contracts/changes-to-002.md)） |
| `imported_at` | `datetime` | |

## 題庫與服務

### QuestionBank（實作 `QuestionCountProvider`）

- 狀態：`_current: GuidedNotesImport | None`，初始為 `None`。
- `get_question_count() -> int`：`len(_current.questions)`，未匯入為 0（**題號數，不是作答格數**）。
- `replace(imp)`：整批替換參照（單一指派，無部分狀態）；只能在持有 `AppState.activity_lock` 時呼叫。
- `current()`、`summary()`、`answer_cells_of(number) -> list[AnswerCell]`（子功能 3、5 使用）。

### GuidedNotesImportService

- 狀態：`_import_in_progress: bool`（初始 False）。
- `service_account_info() -> ServiceAccountInfo`：`{configured, email, setup_hint}`，`setup_hint` 為固定說明文字。
- `import_from(source) -> ImportSummary`：流程見 research R10；任何結束情況都在 `finally` 重設 `_import_in_progress`。

### ImportError

| 欄位 | 型別 | 說明 |
|------|------|------|
| `code` | `ImportErrorCode` | 見下表 |
| `details` | `list[str]` | `CONTENT_MISMATCH` 的逐條原因、API 未啟用的提示等 |
| `extra` | `dict` | 例如 `serviceAccountEmail`、`acceptableFormats`、`setupHint` |

`ImportErrorCode`：`INVALID_LINK`、`SPREADSHEET_NOT_FOUND`、`NOT_A_SPREADSHEET`、`NO_ACCESS`、`EDIT_PERMISSION_REQUIRED`、
`NO_QUESTIONS_FOUND`、`CONTENT_MISMATCH`、`SHEETS_UNAVAILABLE`、`KEY_NOT_CONFIGURED`、`PHASE_LOCKED`、`IMPORT_IN_PROGRESS`。
HTTP 狀態與訊息見 [contracts/http-api.md](./contracts/http-api.md)。API 層把 `ImportError` 轉成子功能 1 的統一錯誤格式
`{"error": {"code", "message", ...extra, "details"}}`。

### CONTENT_MISMATCH 的原因（`details` 每條格式為「工作表!儲存格：原因」）

| 原因 | 觸發條件 |
|------|----------|
| `題號 {n} 沒有作答格` | 題號涵蓋範圍內找不到作答格 |
| `題號 {n} 重複（另見 工作表!儲存格）` | 題號數值在整份試算表中重複 |
| `題號欄有無法辨識的內容「{text}」` | 題號欄中非空、不符題號格式的儲存格（內容起始列以下） |
| `作答格跨越題號 {a} 與 {b}` | 作答欄的合併範圍超出所屬題目的涵蓋範圍 |
| `題數 {n} 超過上限 200` | 全部工作表合計超過 200 題 |

## 兩份範本的預期辨識結果（測試基準）

| 範本 | 版面 | 題號 → 作答格 |
|------|------|---------------|
| `軟工期末專案_題組_範例.xlsx` | 學習單：表頭列 4（`B4` 題號、`G4` 作答）、題號欄 B、作答欄 G、`HEADER` | 1 → G5、G6；2 → G8、G9；3 → G11；4 → G13（4 題、6 格） |
| `軟工期末專案_單題_範例.xlsx` | 同上 | 1 → G5；2 → G7；3 → G9；4 → G11；5 → G13；6 → G15（6 題、6 格） |
