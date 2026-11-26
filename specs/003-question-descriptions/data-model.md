# Data Model: 子功能 2 補充 — 匯入題目敘述

沿用 `specs/002-guided-notes-import/data-model.md`，本文件只列**新增或修改**的部分。未列出的實體（`SpreadsheetRef`、`SpreadsheetSnapshot`、`GridRange`、
`Question`、`GuidedNotesImport`、`QuestionBank`、`GuidedNotesImportService`、`ImportError`）不變。

## 讀取端

### SheetGrid（修改：新增方法）

| 方法 | 說明 |
|------|------|
| `cell(r, c) -> str` | **不變**：`normalize_cell`（NFKC ＋ 去除前後空白），給題號、表頭、列分類使用 |
| `text(r, c) -> str` | **新增**：顯示文字，給敘述使用。`None` → `""`；數字同 `normalize_cell`；字串**不做 NFKC**，`"\r\n"`、`"\r"` → `"\n"`，不去除空白（research D3） |

## 辨識結果

### SheetLayout（修改）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `sheet_name`、`header_row`、`number_column`、`answer_column`、`detected_by` | | 不變 |
| `description_column` | `int \| None` | **新增**，預設 `None`。敘述欄（0 起算）；只在依表頭辨識時可能有值，且 `number_column < description_column < answer_column` |

### AnswerCell（修改）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `sheet_name`、`cell`、`sub_index` | | 不變 |
| `description` | `str` | **新增**，預設 `""`。純文字；去除前後空白；保留中間換行（`\n`）；長度 ≤ `MAX_DESCRIPTION_LENGTH`（500） |
| `description_truncated` | `bool` | **新增**，預設 `False`。原始串接結果超過 500 字時為 `True` |

規則（spec FR-004、research D2）：

- 涵蓋列 = 作答格縱向合併的所有列，否則只有作答格所在列；
- 依列順序取敘述欄的儲存格，合併範圍改取左上角，同一來源只取一次；
- 每個來源取 `text()` 後去除前後空白，非空者以 `"\n"` 串接；
- 沒有敘述欄 → `""`、`False`。

驗證：`len(description) <= 500`；`description_truncated` 為 `True` 時 `len(description) == 500`。

## 給老師的摘要

### AnswerCellSummary（新增）

| 欄位（Python） | JSON | 型別 | 說明 |
|----------------|------|------|------|
| `cell` | `cell` | `str` | `工作表!儲存格`，與 `answerCells` 中同位置的值相同 |
| `description` | `description` | `str` | 可為 `""`（畫面顯示「（無題目敘述）」） |
| `description_truncated` | `descriptionTruncated` | `bool` | |

### QuestionSummary（修改）

| 欄位（Python） | JSON | 型別 | 說明 |
|----------------|------|------|------|
| `number` | `number` | `str` | 不變 |
| `answer_cells` | `answerCells` | `list[str]` | **不變**（保留相容性，research D5） |
| `answer_cell_details` | `answerCellDetails` | `list[AnswerCellSummary]` | **新增**；長度與順序與 `answerCells` 相同 |

### LayoutSummary（修改）

| 欄位（Python） | JSON | 型別 | 說明 |
|----------------|------|------|------|
| 既有欄位 | | | 不變 |
| `description_column` | `descriptionColumn` | `str \| None` | **新增**；欄字母，沒有敘述欄為 `None`／`null` |

### ImportSummary

頂層欄位不變（`title`、`questionCount`、`answerCellCount`、`questions`、`layouts`、`importedAt`）；
`questions` 與 `layouts` 的元素依上表增加欄位。只送給老師；不含試算表 ID 或任何憑證資訊。

## 常數

| 名稱 | 值 | 位置 |
|------|----|------|
| `MAX_DESCRIPTION_LENGTH` | `500` | `backend/app/services/guided_notes_parser.py`（research D4） |
| 敘述表頭中文關鍵字（包含比對） | `題目`、`題幹`、`敘述`、`問題` | 同上 |
| 敘述表頭英文關鍵字（單字比對） | `Question`、`Description`、`Prompt`、`Stem` | 同上 |

## 範本的預期敘述（測試基準）

| 範本 | 作答格 ← 敘述來源 |
|------|-------------------|
| 題組版（學習單，敘述欄 C） | H5←C5、H6←C6、H8←C8、H9←C9、G11←C11、G13←C13（[由 005 修訂](../005-export-and-restart/contracts/changes-to-002.md)：題 1、2 的作答格由 G 欄改為 H 欄，G 欄是小題標號） |
| 單題版（學習單，敘述欄 C） | G5←C5、G7←C7、G9←C9、G11←C11、G13←C13、G15←C15（皆為 `C:F` 合併的左上角） |
| 格式變化版（練習，敘述欄 B） | E3←B3、E4←B4、E5←B5、E6←B6；工作表「說明」不產生題目 |

敘述文字以範本儲存格的原文為準（全形標點不轉換）。題組版題 1 的兩格（`H5`、`H6`，[由 005 修訂](../005-export-and-restart/contracts/changes-to-002.md)，原為 `G5`、`G6`）在測試中以字面值斷言（spec User Story 1 情境 1）；
其餘作答格由測試以 openpyxl 直接讀出來源儲存格的值比對，避免重抄長句。
