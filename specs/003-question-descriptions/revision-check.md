# 「由 003 修訂」核對（T029）

**日期**：2026-11-23｜**方法**：`grep -rn "由 003 修訂" specs/002-guided-notes-import` 共 **12 行**，對應 [changes-to-002.md](./contracts/changes-to-002.md) 總表的 **10 處**
（第 6、7 處在表格各占 2 行）。標註只出現在下表列出的位置，沒有遺漏，也沒有多出的位置。每處與實作逐一核對。

| # | 位置（specs/002-guided-notes-import/…） | 行 | 修訂內容 | 對應程式／測試 | 一致 |
|---|------------------------------------------|----|----------|----------------|------|
| 1 | `spec.md` FR-013 | 226 | 改為匯入每個作答格的題目敘述（純文字）；一題一題號、至少一個作答格、簡答題不變 | `guided_notes_parser.py` 的 `_description_of`；`tests/unit/test_question_descriptions.py` | 是 |
| 2 | `spec.md` Key Entities「題目（Question）」 | 267 | 題目本身不含敘述，敘述記錄在作答格上 | `Question` 沒有敘述欄位（`domain/question.py`）；敘述在 `AnswerCell`；`test_answer_cell_description_defaults` | 是 |
| 3 | `spec.md` Key Entities「作答格（Answer Cell）」 | 268 | 新增題目敘述與是否已截斷 | `AnswerCell.description`、`description_truncated`（`domain/question.py`） | 是 |
| 4 | `data-model.md` `SheetGrid.text` | 36 | 不做 NFKC 的顯示文字；`\r\n`／`\r` → `\n` | `SheetGrid.text()`（`domain/spreadsheet.py`）；`test_text_*`（全形標點保留、換行轉換、不去除空白、None／數字／超出範圍） | 是 |
| 5 | `data-model.md` `SheetLayout.description_column` | 74 | `int \| None`，預設 `None`，0 起算 | `SheetLayout.description_column`（`domain/question.py`）；`test_sheet_layout_keeps_positional_compatibility…`、敘述欄位置測試 | 是 |
| 6a | `data-model.md` `AnswerCell.description` | 94 | 純文字，最多 500 字，可為 `""` | `AnswerCell.description`；`MAX_DESCRIPTION_LENGTH = 500`；長度與原樣保存測試 | 是 |
| 6b | `data-model.md` `AnswerCell.description_truncated` | 95 | 原文超過 500 字時為 `True` | `AnswerCell.description_truncated`；500／501 字、emoji、換行計字測試 | 是 |
| 7a | `data-model.md` `ImportSummary.questions` | 114 | 新增 `answer_cell_details: list[{cell, description, description_truncated}]` | `QuestionSummary.answer_cell_details`、`AnswerCellSummary`（`domain/question.py`）；`api/schemas.py` 的 `QuestionOut`／`AnswerCellOut`；`test_question_summary_descriptions.py`、`test_questions_api.py` | 是 |
| 7b | `data-model.md` `ImportSummary.layouts` | 115 | 新增 `description_column`（欄字母或 `None`） | `LayoutSummary.description_column`；`LayoutOut.description_column`；`test_layouts_have_description_column_letter` | 是 |
| 8 | `contracts/http-api.md` `ImportSummary` 修訂說明 | 32 | `questions[]` 新增 `answerCellDetails`，`layouts[]` 新增 `descriptionColumn` | `test_questions_api.py::test_import_success_returns_summary`（完全相等）、`test_question_descriptions_api.py` | 是 |
| 9 | `contracts/websocket.md` `questions_updated` 修訂說明 | 14 | `summary` 含各作答格敘述與敘述欄；接收對象仍只有老師 | `tests/ws/test_question_descriptions_ws.py`（兩個老師分頁、學生隔離）、既有 `test_questions_updated.py` | 是 |
| 10 | `samples/README.md` 敘述欄說明（T028） | 12 | 補上三份範本的敘述欄（題組版 C、單題版 C、格式變化版 B）與敘述來源 | `test_sample_descriptions_match_the_source_cells`、`test_group_sample_first_question_literals`（三份範本 × 字串／數字） | 是 |

## 實作中發現、需另外說明的差異

這些不是「由 003 修訂」的標註位置，而是 003 自己的文件與實作之間的差異，記錄在此（未改動 spec 文件）：

1. **敘述表頭的長度上限是 11，不是 10。** research D1 與 tasks T010 寫「去除空白後 1～10 字」，但英文關鍵字 `Description` 有 11 個字母，
   而 T005 明確要求 `description` 必須被辨識。實作以常數 `MAX_DESCRIPTION_HEADER_LENGTH = 11`（`guided_notes_parser.py`）處理；
   題號與作答表頭仍是 10 字（`MAX_HEADER_LENGTH`，不變）。T005 要求「超過 10 字的 `題目敘述說明文字很長很長`」不被辨識，該字串 12 字，仍然不符合。
2. **HTTP 回應模型也要修改。** `backend/app/api/schemas.py` 的 `QuestionOut`、`LayoutOut` 以 Pydantic 篩選回應欄位，
   不加上新欄位，`answerCellDetails`／`descriptionColumn` 會從 HTTP 回應消失（而 WebSocket 因直接用 `to_dict()` 仍有，導致兩者不一致）。
   tasks T019 沒有列出這個檔案；已新增 `AnswerCellOut`、`QuestionOut.answer_cell_details`、`LayoutOut.description_column`。
