# 圖表與程式碼一致性檢查（constitution 原則 VIII）— 子功能 2 補充：題目敘述

**日期**：2026-11-23｜**範圍**：`diagrams/sf2-class.puml`、`diagrams/sf2-sequence.puml`、`diagrams/system-component.puml`
**方法**：依 [quickstart.md](./quickstart.md) §4 逐項比對圖與 `backend/app/`、`frontend/src/`。003 的規劃階段已先把敘述相關內容畫進圖，
所以這次是驗證，而非補畫。不一致時以實作符合 spec 為準更新 `.puml`，並以
`java -jar plantuml.jar diagrams/sf2-class.puml diagrams/sf2-sequence.puml diagrams/system-component.puml` 重新產生 PNG（無語法錯誤，已檢視輸出）。

## 結果摘要

- quickstart §4 的 7 個比對項目在結構與行為上**都一致**；比對時發現 **5 項細節差異**（D1–D5：表頭長度上限、私有輔助方法、
  `descriptionOf` 簽名、HTTP 回應模型、元件圖狀態註解），全部更新圖表，**沒有修改程式**。

## quickstart §4 比對表

| 圖中元素 | 程式位置 | 一致 |
|----------|----------|------|
| `SheetGrid.text()` | `backend/app/domain/spreadsheet.py`：不做 NFKC、`\r\n`／`\r` → `\n`、不去除空白；`cell()` 不變 | 是 |
| `SheetLayout.descriptionColumn` | `backend/app/domain/question.py`：`int \| None = None`，加在 `detected_by` 之後 | 是 |
| `AnswerCell.description`、`descriptionTruncated` | 同上：`str = ""`、`bool = False` | 是 |
| `AnswerCellSummary`、`QuestionSummary.answerCellDetails`、`LayoutSummary.descriptionColumn` | 同上；`to_dict()` 輸出 `cell`／`description`／`descriptionTruncated`、`answerCellDetails`、`descriptionColumn`；關聯 `QuestionSummary *-- AnswerCellSummary` 圖上已有 | 是（HTTP 模型見 D4） |
| `GuidedNotesParser.isDescriptionHeader`、`findHeader`（含敘述欄）、`descriptionOf`、上限 500 | `backend/app/services/guided_notes_parser.py` | 是（細節見 D1、D2、D3） |
| 時序圖 `descriptionOf` 步驟與純文字顯示 | 解析器 `_make_answer_cell` → `_description_of`；`QuestionImportPanel.tsx` 以文字節點輸出、`white-space: pre-wrap` | 是 |
| `questions_updated` 只送老師 | `backend/app/services/broadcaster.py`（不變）；`tests/ws/test_question_descriptions_ws.py` 驗證學生收不到任何敘述或題號 | 是 |

## 差異與處理

| # | 差異 | 處理 | 位置 |
|---|------|------|------|
| D1 | 敘述表頭的長度上限：圖與 research D1 沒有區分，隱含「表頭格不超過 10 字」；實作為 11（`MAX_DESCRIPTION_HEADER_LENGTH`），因為英文關鍵字 `Description` 有 11 個字母，而 tasks T005 要求 `description` 必須被辨識。題號類與作答類仍是 10 字 | 更新圖：`isDescriptionHeader` 標註「1～11 字」，解析器註解 §6 說明原因，並列出兩個常數 | `guided_notes_parser.py` |
| D2 | 解析器有一個圖上沒有的私有方法 `_make_answer_cell`（建立 `AnswerCell` 時呼叫 `_description_of`） | 新增 `-makeAnswerCell(...)` | `guided_notes_parser.py` |
| D3 | `descriptionOf` 的參數：圖上是「作答格涵蓋列範圍、敘述欄」，實作是（作答格所在列、作答欄、敘述欄），涵蓋列範圍由方法依作答格是否為縱向合併左上角自行決定 | 修正簽名並在註解 §6 補一句說明 | `guided_notes_parser.py` |
| D4 | HTTP 回應另有 Pydantic 模型（`QuestionOut`、`AnswerCellOut`、`LayoutOut`），欄位沒對齊就會讓新欄位從 HTTP 回應消失，而 WebSocket 直接送 `to_dict()`，兩者會不一致；圖上沒有提到這層 | 在 `ImportSummary` 註解加上說明 | `api/schemas.py` |
| D5 | 元件圖 SF2 註解寫「補充：題目敘述，規格中」，已不是事實 | 改為「含補充：題目敘述，純文字、只給老師」 | — |

## 其餘核對一致的項目

- 類別圖：`SheetGrid.text`（補充）、`SheetLayout.descriptionColumn`、`AnswerCell` 的兩個新欄位與註解（只存純文字、最多 500 字）、
  `ImportSummary`／`QuestionSummary`／`AnswerCellSummary`／`LayoutSummary` 的欄位與多重性、`GuidedNotesImport.toSummary()`。
- 時序圖：第 2 段 `detectLayout`（兩欄之間找敘述類表頭、備援沒有敘述欄）→ 每個作答格 `descriptionOf` → `ParseResult`（含敘述與敘述欄）→
  取得 `activityLock` → `replace` → 只送老師的 `questions_updated`（含敘述）→ 前端顯示（純文字、保留換行、每題可收合、
  空白顯示「（無題目敘述）」、截斷時標示、「辨識細節」含敘述欄）。實作順序與圖一致，不需修改時序圖。
- 元件圖：`GuidedNotesParser` 的標籤「題號、作答格與題目敘述動態辨識」與 `NotesReader → Detector` 的說明、
  `TImport ..> SessionProv`（訂閱題號清單與敘述，只有老師）與實作一致。

## 重新產生 PNG

```powershell
java -jar plantuml.jar diagrams/sf2-class.puml diagrams/sf2-sequence.puml diagrams/system-component.puml
```

`sf2-class.png`、`system-component.png` 有更新；`sf2-sequence.png` 重新產生後內容不變。
