# Implementation Plan: 子功能 2 補充 — 匯入題目敘述（純文字）

**Branch**: `003-question-descriptions` | **Date**: 2026-11-23 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/003-question-descriptions/spec.md`

## Summary

匯入 Guided Notes 時，除了子功能 2 的題號與作答格，再由表頭文字辨識「敘述欄」（只在題號欄與作答欄之間找），
把每個作答格涵蓋列範圍內的敘述欄非空儲存格依列順序以換行串接，成為該作答格的純文字敘述（上限 500 字，超過截斷並標記）。
`AnswerCell` 新增 `description`、`description_truncated`，`SheetLayout` 新增 `description_column`；
給老師的 `ImportSummary`（HTTP 與 `questions_updated`）以**新增欄位**的方式帶出敘述（`answerCellDetails`、`descriptionColumn`），既有欄位不變。
前端老師確認畫面以 React 文字節點、`white-space: pre-wrap` 顯示敘述，每題可收合，不渲染任何標籤。學生端不變。
解析器仍為純函式；匯入流程、匯入鎖、錯誤代碼完全沿用子功能 2。

## Technical Context

**Language/Version**: Python 3.14（後端）、TypeScript（前端，Node 24）

**Primary Dependencies**: FastAPI、google-api-python-client／google-auth（沿用，不新增）；React 19、Vite、React Router（沿用，不新增）

**Storage**: 執行期記憶體（`QuestionBank`，沿用）

**Testing**: pytest（anyio、`FakeSheetsGateway`，不連網）；Vitest ＋ Testing Library；真實 Google 試算表人工驗證（模板）

**Target Platform**: 本機（Windows 開發環境，瀏覽器多分頁）

**Project Type**: Web 應用（`backend/` ＋ `frontend/`）

**Performance Goals**: 100 題以內從送出到顯示含敘述的題號清單 ≤ 10 秒（spec SC-008）；其他老師分頁 ≤ 2 秒（SC-006）

**Constraints**:
- 解析器為純函式、不寫死儲存格（原則 IV）；
- 敘述只以純文字顯示（FR-007）；
- 學生在「準備中」收不到任何題目資訊（原則 II、FR-012）；
- 不新增錯誤類型（FR-015）；
- 子功能 1、2 既有測試全部通過（research D8）。

**Scale/Scope**: 最多 200 題；每個敘述最多 500 字（research D4）

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 原則 | 檢核 | 結果 |
|------|------|------|
| I. 核心功能完整性 | 擴充「匯入 Guided Notes 題目」：保存每個作答格的題目敘述，供子功能 3＋4 顯示；作答格位置與試算表 ID 不變（子功能 5 不受影響） | ✅ |
| II. 公平性與資訊隔離 | 敘述只出現在給老師的 `ImportSummary` 與 `questions_updated`；學生 snapshot／API 不變，並新增自動測試確認「準備中」學生收不到敘述 | ✅ |
| III. 伺服器為時間權威 | 不涉及時間判定 | ✅ N/A |
| IV. 動態匯入匯出 | 敘述欄只依表頭文字辨識（research D1），不寫死欄位；以兩份範本、格式變化表單及程式建立的表單測試 | ✅ |
| V. CSV 匯出 | 不適用 | ✅ N/A |
| VI. 機敏資料保護 | 不新增任何金鑰或設定；敘述不含憑證資訊；`test_no_secrets_leak` 持續有效 | ✅ |
| VII. 技術棧 | 沿用 React ＋ FastAPI；不新增相依套件（不引入 Markdown／HTML 解析或清理套件） | ✅ |
| VIII. PlantUML 設計優先 | 以 `sf2-class`、`sf2-sequence`、`system-component` 為藍圖；Phase 1 依 research 調整圖並重新產生 PNG；quickstart §4 列出實作後一致性檢查 | ✅ |
| IX. 本機模擬 | 不變 | ✅ |
| X. 人工與自動驗證 | pytest ＋ Vitest 自動測試；quickstart §3 真實 Google 試算表人工驗證模板（由人填寫） | ✅ |
| XI. 子功能拆分 | 本補充有自己的 spec／plan／tasks；對子功能 2 文件的修改集中列在 `contracts/changes-to-002.md`，並在 specs/002 受影響段落標註「由 003 修訂」 | ✅ |

**Post-design re-check**（Phase 1 完成後）：設計未新增學生可見的資料、未新增相依套件、未寫死欄位；全部通過。

## Design Blueprint（依 diagrams/）

| 圖中元素 | 實作位置 | 本次變更 |
|----------|----------|----------|
| `SheetGrid.text(r, c)` | `backend/app/domain/spreadsheet.py` | 新增：顯示文字，不做 NFKC，`\r\n` → `\n`（research D3） |
| `SheetLayout.descriptionColumn` | `backend/app/domain/question.py` | 新增欄位 `description_column: int \| None = None` |
| `AnswerCell.description`、`descriptionTruncated` | 同上 | 新增欄位（預設 `""`、`False`） |
| `AnswerCellSummary`、`QuestionSummary.answerCellDetails`、`LayoutSummary.descriptionColumn` | 同上 | 新增；`answerCells` 保留（research D5） |
| `GuidedNotesParser.isDescriptionHeader`、`findHeader`（含敘述欄）、`descriptionOf` | `backend/app/services/guided_notes_parser.py` | 新增函式與私有方法；`classify_header` 不變（research D1、D2、D4） |
| `GuidedNotesImportService`、`QuestionBank`、`PhaseBroadcaster` | 既有檔案 | **不變**（摘要由 `to_summary()`／`to_dict()` 自動帶出） |
| 老師前端「題目匯入畫面」 | `frontend/src/features/question-import/QuestionImportPanel.tsx`、`frontend/src/api/types.ts` | 新增「題目敘述」區塊與型別欄位（research D6） |

### 圖表調整（Phase 1 已完成並重新產生 PNG）

- `sf2-class.puml`：
  - `classifyHeader` 改回只回傳 `number | answer`，新增 `isDescriptionHeader`；
  - `SheetGrid` 新增 `text(r, c)`；
  - `QuestionSummary` 保留 `answerCells: List<String>`，新增 `answerCellDetails: List<AnswerCellSummary>`；
  - 解析器備註補上上限 500 字。
- `sf2-sequence.puml`：`descriptionOf` 註明使用不做 NFKC 的顯示文字與 500 字上限。
- `system-component.puml`：不需調整（spec 階段已更新）。

## Project Structure

### Documentation (this feature)

```text
specs/003-question-descriptions/
├── spec.md
├── plan.md              # 本檔
├── research.md          # D1–D9
├── data-model.md        # 新增與修改的欄位
├── quickstart.md        # 自動測試、人工驗證模板、圖表一致性檢查
├── contracts/
│   ├── changes-to-002.md   # 對 specs/002 http-api、websocket、data-model、spec、samples/README 的變更總表
│   ├── http-api.md         # ImportSummary 新版範例
│   └── websocket.md        # questions_updated 新版範例
├── checklists/requirements.md
├── tasks.md             # /speckit-tasks 產生
│   # 以下由 implement 階段建立
├── regression-baseline.md   # T001／T032：既有測試數量基準與回歸結果
├── revision-check.md        # T029：10 處「由 003 修訂」核對
├── manual-verification.md   # T033 模板；T034 由人填寫
└── diagram-consistency.md   # T035：圖表與程式碼一致性
```

另外修改 `specs/002-guided-notes-import/` 中受影響的段落，皆標註「由 003 修訂」：
- spec FR-013 與 Key Entities；
- data-model；
- contracts/http-api、contracts/websocket；
- 實作階段再加上 `samples/README.md`。

完整清單見 `contracts/changes-to-002.md`。

### Source Code (repository root)

```text
backend/
├── app/
│   ├── domain/
│   │   ├── spreadsheet.py          # 修改：SheetGrid.text()
│   │   └── question.py             # 修改：AnswerCell、SheetLayout、AnswerCellSummary、QuestionSummary、LayoutSummary
│   └── services/
│       └── guided_notes_parser.py  # 修改：is_description_header、find_header、_description_of、MAX_DESCRIPTION_LENGTH
└── tests/
    ├── unit/
    │   ├── test_question_descriptions.py              # 新增：保留原文、範本敘述、程式建立的表單、關鍵字、截斷
    │   ├── test_question_summary_descriptions.py      # 新增：摘要新欄位（answerCellDetails、descriptionColumn）
    │   ├── test_question_descriptions_performance.py  # 新增：100 題解析＋摘要 < 2 秒（SC-008）
    │   └── test_spreadsheet_model.py                  # 不修改；SheetGrid.text() 測試放在新檔
    ├── api/
    │   ├── test_questions_api.py                      # 只修訂兩個完全相等的預期值（由 003 修訂）
    │   └── test_question_descriptions_api.py          # 新增：無敘述欄、敘述全空、只有圖片仍可匯入
    └── ws/
        └── test_question_descriptions_ws.py           # 新增：老師收到敘述、學生收不到

frontend/src/
├── vite-env.d.ts                                        # 可能新增：`?raw` 匯入的型別（/// <reference types="vite/client" />）
├── api/types.ts                                         # 修改：AnswerCellSummary、answerCellDetails?、descriptionColumn?
└── features/question-import/
    ├── QuestionImportPanel.tsx                          # 修改：題目敘述區塊、版面說明加敘述欄
    ├── QuestionDescriptions.test.tsx                    # 新增：純文字顯示、換行、收合、無敘述、截斷、同步
    └── noUnsafeHtml.test.ts                             # 新增：原始碼不含 dangerouslySetInnerHTML／innerHTML、無 Markdown／HTML 套件
```

**Structure Decision**：沿用子功能 1、2 的 `backend/` ＋ `frontend/` 結構；不新增模組或套件，變更集中在資料模型、解析器與匯入畫面。

## Complexity Tracking

無違反 constitution 的設計，不需填寫。
