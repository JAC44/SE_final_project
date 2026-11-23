# 對子功能 2 文件的變更總表

本補充修訂 `specs/002-guided-notes-import/` 下列段落；每處在 specs/002 原文中都標註「由 003 修訂」並連回本檔。
所有變更都是**新增欄位**，既有欄位的名稱、型別與意義不變（research D5）。

## 1. contracts/http-api.md（`ImportSummary`）

| 位置 | 原內容 | 修訂後 |
|------|--------|--------|
| `questions[]` | `{ number, answerCells: string[] }` | 新增 `answerCellDetails: AnswerCellSummary[]`；`answerCells` 保留 |
| `AnswerCellSummary`（新型別） | — | `{ cell: string, description: string, descriptionTruncated: boolean }` |
| `layouts[]` | `{ sheetName, headerRow, numberColumn, answerColumn, detectedBy }` | 新增 `descriptionColumn: string \| null` |
| 說明 | 「不含試算表 ID、題目敘述或任何憑證資訊」 | 「不含試算表 ID 或任何憑證資訊；含各作答格的題目敘述（純文字，只給老師）」 |

端點、錯誤代碼、HTTP 狀態、錯誤訊息、檢查順序：**不變**。新版範例見 [http-api.md](./http-api.md)。

## 2. contracts/websocket.md（`questions_updated`）

| 位置 | 原內容 | 修訂後 |
|------|--------|--------|
| `summary` | `ImportSummary`，格式同 http-api.md | 同左；因 `ImportSummary` 新增欄位而**含各作答格敘述** |
| 接收對象 | 只送給老師連線 | **不變**；學生連線與學生 `snapshot` 仍不含任何題目資訊（含敘述） |

新版範例見 [websocket.md](./websocket.md)。

## 3. data-model.md

| 實體 | 修訂 |
|------|------|
| `SheetGrid` | 新增方法 `text(r, c)`（不做 NFKC 的顯示文字） |
| `SheetLayout` | 新增 `description_column: int \| None` |
| `AnswerCell` | 新增 `description: str`、`description_truncated: bool` |
| `ImportSummary` | `questions` 元素新增 `answer_cell_details`；`layouts` 元素新增 `description_column`；不再寫「不含題目敘述」 |

詳細欄位見 [../data-model.md](../data-model.md)。

## 4. spec.md

| 位置 | 修訂 |
|------|------|
| FR-013 | 「系統 MUST NOT 匯入題目敘述，題目僅以題號表示」→ 改由 003 匯入每個作答格的敘述；其餘（一題一題號、至少一個作答格、簡答題）不變 |
| Key Entities「題目」「作答格」 | 「不含題目敘述」→ 敘述記錄在作答格上 |

## 4-1. samples/README.md

| 位置 | 修訂 |
|------|------|
| 「預期辨識結果」欄 | 補上三份範本辨識出的敘述欄：題組版 `C`、單題版 `C`、格式變化版 `B`；加註「由 003 修訂」（tasks T028） |

範本 .xlsx 本身不修改。

## 「由 003 修訂」標註總表（共 10 處，tasks T029 核對）

| # | 檔案 | 位置 |
|---|------|------|
| 1 | `spec.md` | FR-013 |
| 2 | `spec.md` | Key Entities「題目（Question）」 |
| 3 | `spec.md` | Key Entities「作答格（Answer Cell）」 |
| 4 | `data-model.md` | `SheetGrid.text` |
| 5 | `data-model.md` | `SheetLayout.description_column` |
| 6 | `data-model.md` | `AnswerCell.description`／`description_truncated`（表格 2 行） |
| 7 | `data-model.md` | `ImportSummary` 的 `answer_cell_details` 與 `description_column`（表格 2 行） |
| 8 | `contracts/http-api.md` | `ImportSummary` 修訂說明 |
| 9 | `contracts/websocket.md` | `questions_updated` 修訂說明 |
| 10 | `samples/README.md` | 敘述欄說明（實作階段 T028 加入） |

## 5. 未修訂（確認不受影響）

- `contracts/sheets-gateway.md`：讀取方式不變（`FORMATTED_VALUE` 已含敘述文字）。
- `research.md`、`plan.md`、`tasks.md`、`quickstart.md`：子功能 2 已完成的歷史紀錄，不改寫；補充內容以本目錄為準。
- 子功能 2 的錯誤代碼表、匯入鎖、全有或全無、`QuestionBank` 與 `GuidedNotesImportService` 的介面。

## 6. 既有測試的對應修訂

只有 `backend/tests/api/test_questions_api.py` 以完全相等比對 `questions` 與 `layouts`，需在預期值加入新欄位並註記「由 003 修訂」；
其餘子功能 1、2 測試不修改，且必須全部通過（research D8）。
