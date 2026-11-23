# Tasks: 子功能 2 補充 — 匯入題目敘述（純文字）

**Input**: Design documents from `specs/003-question-descriptions/`（plan.md、spec.md、research.md D1–D9、data-model.md、contracts/、quickstart.md）與 `diagrams/sf2-class.puml`、`diagrams/sf2-sequence.puml`

**Tests**: 需要（使用者要求 TDD：解析器為純函式，先寫測試、確認紅燈再實作）。

**Organization**: 依 spec 的 User Story 分組；每組可獨立實作與測試。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 可平行（不同檔案、不依賴未完成的任務）
- **[Story]**: 對應 spec 的 User Story（US1–US4）

## 共通約定

- 後端指令在 `backend/` 執行（`uv run pytest …`），前端在 `frontend/` 執行（`npm test`、`npm run build`）。
- 新增的後端解析測試集中在 `backend/tests/unit/test_question_descriptions.py`，沿用 `backend/tests/unit/test_guided_notes_parser.py` 的寫法：
  快照一律來自 `FakeSheetsGateway.from_rows(...)` 或 `FakeSheetsGateway.from_xlsx(...)` 的 `fetch_snapshot()`，不連網。
  可從 `test_guided_notes_parser.py` 匯入 `snapshot_of_xlsx`、`snapshot_of_rows`、`parse_rows`、`answers_of` 與範本路徑常數。
- 「確認紅燈」：寫完測試後先執行一次，記錄失敗（或匯入錯誤）再開始實作；實作後同一批測試必須轉綠。
- **子功能 1、2 的既有測試只有 `backend/tests/api/test_questions_api.py` 的兩個預期值可以修改（T017）**；其餘既有測試檔一行不改。

---

## Phase 1: Setup

- [ ] T001 在分支 `003-question-descriptions` 建立基準：執行 `cd backend; uv run pytest -q`、`cd frontend; npm test`、`cd frontend; npm run build`，
  確認全部通過，並把後端與前端的測試數量記在 `specs/003-question-descriptions/regression-baseline.md`（T032 比對用；不記錄任何金鑰或環境變數值）

---

## Phase 2: Foundational（所有 User Story 的前置）

**Purpose**: 「保留原文」的讀法與資料模型新欄位；US1–US4 都依賴。

- [ ] T002 撰寫 `backend/tests/unit/test_question_descriptions.py` 的第一批測試（確認紅燈）：
  - `SheetGrid.text(r, c)`：
    - **不會把全形標點改成半形**：`，`、`？`、`（`、`）`、`「`、`」`、`：`，以及全形英數字 `ＡＢＣ１２３` 皆原樣保留；同一格的 `cell()` 仍做 NFKC（對照組）。
    - `"\r\n"`、`"\r"` 轉成 `"\n"`。
    - 不去除前後空白；`None` → `""`；`1.0` → `"1"`；`1` → `"1"`；超出範圍 → `""`。
  - 資料模型預設值：
    - `AnswerCell(sheet, cell, sub_index)` 的 `description == ""`、`description_truncated is False`；
    - `SheetLayout(...)` 以既有的五個位置參數建立時 `description_column is None`。
- [ ] T003 [P] 在 `backend/app/domain/spreadsheet.py` 的 `SheetGrid` 新增 `text(r, c) -> str`（research D3、data-model「SheetGrid」）。
  數字沿用 `normalize_cell` 的數字規則；字串不做 NFKC，只把 `"\r\n"`／`"\r"` 換成 `"\n"`，不去除空白。`cell()` 不改。
- [ ] T004 [P] 在 `backend/app/domain/question.py` 新增欄位（data-model「SheetLayout」「AnswerCell」），T002 轉綠：
  - `SheetLayout.description_column: int | None = None`，加在 `detected_by` 之後，保留既有位置參數相容。
  - `AnswerCell.description: str = ""`：純文字，「長度 ≤ `MAX_DESCRIPTION_LENGTH`（500）」。
  - `AnswerCell.description_truncated: bool = False`：「`True` 時 `len(description) == 500`」。

**Checkpoint**: `uv run pytest -q` 全綠（含子功能 1、2 全部既有測試）。

---

## Phase 3: User Story 1 — 匯入時一併取得每個作答格的題目敘述（P1）🎯 MVP

**Goal**: 解析器辨識敘述欄，依「作答格涵蓋列範圍內敘述欄的非空儲存格，依列順序以換行串接」取得每個作答格的敘述。

**Independent Test**: 以題組版範本解析，`G5`、`G6` 分別得到 `C5`、`C6` 的原文，題數與作答格位置與子功能 2 相同。

### Tests（先寫，確認紅燈）

- [ ] T005 [US1] 在 `backend/tests/unit/test_question_descriptions.py` 新增 `is_description_header` 的參數化測試（research D1）：
  - **辨識為敘述表頭**（中文以包含比對）：`題目`、`題幹`、`題目敘述`、`題目內容`、`問題`、`敘 述`（含空白）。
  - **辨識為敘述表頭**（英文以單字比對、不分大小寫）：`Question`、`description`、`Prompt`、`STEM`。
  - **全形英文表頭**：不直接呼叫 `is_description_header`，而是以 `parse_rows` 建出表頭為 `題號｜Ｑｕｅｓｔｉｏｎ｜作答` 的表單，確認 `layouts[0].description_column == 1`（全形經 `cell()` 的 NFKC 轉為半形後被辨識）。
  - **不是敘述表頭**：
    - 英文單字比對：`Questions`、`Stems`、`Prompting`；
    - **已算題號或作答表頭的格子不採用**：`題目編號`、`Question No`（題號類）、`答案`、`Answer`（作答類）、`題號答案`（兩類兼具，子功能 2 已拒絕）；
    - 其他：超過 10 字的 `題目敘述說明文字很長很長`、空字串。
- [ ] T006 [US1] 在同檔新增敘述欄位置的測試（以 `parse_rows` 建立）：
  - 表頭 `題號｜題目｜作答` → `description_column == 1`。
  - 合併表頭 `B1:D1`「題目」→ 取最左欄 `B`。
  - 兩欄之間有兩個敘述表頭 → 取最左側。
  - 敘述表頭在題號欄左側或作答欄右側 → `None`。
  - 備援辨識（沒有表頭）→ `None`。
  - **不影響既有辨識**：在子功能 2 的表頭與備援測試資料中加入敘述表頭，`header_row`、`number_column`、`answer_column`、`detected_by` 與 `answers_of(...)` 皆和未加入時相同。
- [ ] T007 [US1] 在同檔新增敘述串接測試（spec FR-004、research D2）：
  - 單列：`G2` ← `C2`。
  - **作答格縱向合併跨兩列**：`G2:G3` 合併，`C2`「第一行」、`C3`「第二行」→ `"第一行\n第二行"`。
  - **敘述欄縱向合併**：
    - `C2:C3` 合併、作答格 `G2`、`G3` 各自 → 兩格敘述都是 `C2` 內容；
    - 作答格 `G2:G3` 與敘述 `C2:C3` 都合併 → 只取一次（不重複）。
  - **敘述欄橫向合併**：`C2:F2` → 取 `C2` 內容。
  - 範圍內的空白格與只有空白的格子略過。
  - 不讀取涵蓋範圍以外的列：敘述只寫在題號列、作答格在下一列 → `""`。
  - 儲存格內 `"\r\n"` → `"\n"`；全形標點原樣；整體去除前後空白、中間換行保留。
  - **敘述不當題號依據**（spec FR-016）：敘述欄內容為 `1`、`Q2`、`（3）`、`第4題` 這類題號寫法時，題數、題號與作答格位置和敘述為一般文字時相同，且這些文字原樣成為敘述。
- [ ] T008 [US1] 在同檔新增三份範本的預期敘述（data-model「範本的預期敘述」，`numbers="string"` 與 `"number"` 各跑一次）：
  - 題組版：`G5`、`G6` 以字面值斷言 spec User Story 1 情境 1 的兩句原文；其餘作答格以 openpyxl 讀出對應 `C` 欄儲存格原值比對。
  - 單題版：`G5…G15` ← `C5…C15`。
  - 格式變化版：`E3←B3`、`E4←B4`、`E5←B5`、`E6←B6`。
  - 三份的 `layouts[*].description_column` 分別為 `2`、`2`、`1`。
  - 題數、題號與作答格位置與 `test_guided_notes_parser.py` 的 `GROUP_EXPECTED`、`SINGLE_EXPECTED` 及格式變化預期相同。
- [ ] T009 [US1] 執行 `uv run pytest tests/unit/test_question_descriptions.py -q`，確認 T005–T008 為紅燈（`is_description_header` 不存在、敘述為空），記錄失敗數

### Implementation

- [ ] T010 [US1] 在 `backend/app/services/guided_notes_parser.py` 新增 `is_description_header(text: str) -> bool` 與關鍵字常數，`classify_header` 不改（research D1）：
  - `_DESCRIPTION_WORDS_CN = ("題目", "題幹", "敘述", "問題")`，以包含比對；
  - 英文 `re.compile(r"(?<![A-Za-z])(?:Question|Description|Prompt|Stem)(?![A-Za-z])", re.IGNORECASE)`；
  - 去除空白後長度 1～`MAX_HEADER_LENGTH`；
  - 符合題號類或作答類任一關鍵字者回傳 `False`：把 `classify_header` 內判斷兩類的邏輯抽成私有 `_header_flags(text) -> (is_number, is_answer)` 共用，`classify_header` 對外行為不變。
- [ ] T011 [US1] 在同檔修改 `_SheetParser.find_header()`：找到題號欄與作答欄後，在同列 `number_col + 1 … answer_col - 1` 由左到右找第一個 `is_description_header(self.g.cell(r, c))` 為真的欄作為敘述欄。
  - 回傳 `(header_row, number_col, answer_col, description_col | None)`；
  - `parse()` 建立 `SheetLayout` 時帶入 `description_column`；
  - 備援路徑一律 `None`。
- [ ] T012 [US1] 在同檔新增 `_SheetParser._description_of(row, answer_col, description_col) -> tuple[str, bool]`，並在 `_answer_cells()` 建立每個 `AnswerCell` 時填入 `description`、`description_truncated`（research D2）：
  - 涵蓋列：作答格左上角為縱向合併時用合併的所有列，否則只有該列；
  - 依列順序取 `(row, description_col)`；在合併內則改用合併左上角，以 `seen` 集合避免重複；
  - 每格 `self.g.text()` 去除前後空白後非空才收集，以 `"\n"` 串接，再去除整體前後空白；
  - `description_col is None` → `("", False)`；
  - 此任務先回傳 `(text, False)`，長度上限由 T024 處理。
  - 執行 T009 的指令，T005–T008 全綠；`test_guided_notes_parser.py` 的純函式檢查（不 import integrations／I/O）仍通過。

**Checkpoint**: 解析器可獨立產生含敘述的 `ParseResult`；`uv run pytest -q` 全綠。

---

## Phase 4: User Story 2 — 老師在確認畫面檢視題目敘述（P1）

**Goal**: `ImportSummary`（HTTP 與 `questions_updated`）以新增欄位帶出敘述，只給老師；老師畫面每題可收合地顯示各作答格敘述，其他分頁同步。

**Independent Test**: 匯入題組版後，HTTP 回應與另一個老師分頁的 `questions_updated` 都含 `answerCellDetails`；畫面「題目敘述」區塊顯示題 1 兩格各自的敘述，可收合。

### Tests（先寫，確認紅燈）

- [ ] T013 [P] [US2] 新增 `backend/tests/unit/test_question_summary_descriptions.py`（contracts/http-api.md「欄位規則」）：
  - `GuidedNotesImport.to_summary().to_dict()` 的每題含 `answerCells`（不變）與 `answerCellDetails`；
  - `len(answerCellDetails) == len(answerCells)`，且 `answerCellDetails[i]["cell"] == answerCells[i]`；
  - 每項只有 `cell`、`description`、`descriptionTruncated` 三個鍵；
  - `layouts[*]["descriptionColumn"]` 為欄字母或 `None`；頂層鍵集合不變。
- [ ] T014 [P] [US2] 新增 `backend/tests/ws/test_question_descriptions_ws.py`（沿用 `backend/tests/ws/test_questions_updated.py` 的 `connect` 寫法與 conftest fixture）：
  - 兩個老師連線都收到 `questions_updated`，`summary.questions[0].answerCellDetails` 含 `G5`、`G6` 的敘述；
  - 匯入後 `GET /api/questions/import-status` 的 `current` 也含相同敘述（新開分頁可載入，spec FR-011）。
- [ ] T015 [P] [US2] 在 `frontend/src/api/types.ts` 新增型別（research D5）：
  - `AnswerCellSummary { cell: string; description: string; descriptionTruncated: boolean }`；
  - `QuestionSummary.answerCellDetails?: AnswerCellSummary[]`；
  - `LayoutSummary.descriptionColumn?: string | null`。
  
  新欄位為可省略，既有測試的範例資料不需修改。
- [ ] T016 [US2] 新增 `frontend/src/features/question-import/QuestionDescriptions.test.tsx`（沿用 `frontend/src/test/renderWithSession.tsx` 與 `fakeWebSocket.ts`）：
  - 有 `aria-label="題目敘述"` 區塊；
  - 每題一個預設展開的 `<details>`，summary 為「題號 {n} 的敘述」，點擊後收合、再點展開；
  - 依題內順序顯示「第 1 格（學習單!G5）」「第 2 格（學習單!G6）」與各自的敘述；
  - `description` 為 `""` 或缺少 `answerCellDetails` → 顯示「（無題目敘述）」；
  - 「辨識細節」的版面說明含「敘述欄 C」；`descriptionColumn` 為 `null` 或缺少時含「未找到敘述欄」；
  - 收到 `questions_updated` 後畫面更新為新敘述；
  - 收合狀態不寫入任何瀏覽器儲存。
- [ ] T017 [US2] **修訂** `backend/tests/api/test_questions_api.py` 的 `test_import_success_returns_summary`（由 003 修訂，contracts/changes-to-002.md §6）：
  - `body["questions"]` 的預期值每題加入完整的 `answerCellDetails`：6 格皆寫出 `cell`、題組版範本原文 `description`、`descriptionTruncated: False`；
  - `body["layouts"]` 的預期值加入 `"descriptionColumn": "C"`；
  - 在兩處預期值上方加註解 `# 由 003 修訂：specs/003-question-descriptions/contracts/changes-to-002.md §6`。
  
  **兩處仍必須以 `==` 完全相等比對整個串列，不可改成部分比對**（不可用 `in`、子集合、只比對部分鍵或刪除欄位）。此檔其他測試一行不改。
  此任務在實作（T019）之前完成；修訂後的預期值在 T019 完成前必然失敗，作為本 User Story 後端的紅燈之一。
- [ ] T018 [US2] 執行 `uv run pytest tests/unit/test_question_summary_descriptions.py tests/ws/test_question_descriptions_ws.py tests/api/test_questions_api.py -q` 與 `npm test -- QuestionDescriptions`，確認 T013、T014、T016、T017 為紅燈並記錄（`test_questions_api.py` 中只有 `test_import_success_returns_summary` 應失敗）

### Implementation

- [ ] T019 [US2] 在 `backend/app/domain/question.py` 實作摘要欄位（data-model「AnswerCellSummary」「QuestionSummary」「LayoutSummary」）：
  - 新增 `AnswerCellSummary(cell, description, description_truncated)`，`to_dict()` 輸出 `{cell, description, descriptionTruncated}`；
  - `QuestionSummary` 保留 `answer_cells: list[str]`，新增 `answer_cell_details: list[AnswerCellSummary]`；
  - `LayoutSummary` 新增 `description_column: str | None`（`column_letter` 或 `None`）；
  - 更新 `GuidedNotesImport.to_summary()`；`ImportSummary` docstring 改為「不含試算表 ID 或任何憑證資訊；含各作答格敘述（只給老師）」。
  
  `GuidedNotesImportService`、`QuestionBank`、`PhaseBroadcaster` 不改。T013、T014、T017 轉綠。
- [ ] T020 [US2] 在 `frontend/src/features/question-import/QuestionImportPanel.tsx` 的 `ImportedSummary` 新增「題目敘述」區塊，並在 `describeLayout` 原字串後加「、敘述欄 {X}」或「、未找到敘述欄」（research D6）：
  - 敘述以 React 文字節點輸出於 `<p className="question-description">`；
  - 不使用 `dangerouslySetInnerHTML`／`innerHTML`，不新增套件；
  - 既有的「題號清單」與「辨識細節」文字不變。
  
  T016 轉綠。

**Checkpoint**: 後端 `uv run pytest -q`、前端 `npm test` 與 `npm run build` 全綠。

---

## Phase 5: User Story 3 — 敘述以純文字安全顯示（P1）

**Goal**: 敘述最多 500 字（以字元數計），超過截斷並標示；任何標籤、Markdown、網址都原樣顯示為文字，保留換行。

**Independent Test**: 含 `<script>alert(1)</script>`、`<b>粗體</b>`、`**粗體**`、`[連結](https://example.com)`、多行與 501 字的敘述，畫面逐字顯示、無任何元素被渲染、截斷有標示。

### Tests（先寫，確認紅燈）

- [ ] T021 [US3] 在 `backend/tests/unit/test_question_descriptions.py` 新增長度與原樣保存測試（research D4）：
  - **以字元數計**：剛好 500 字（中文字）→ 完整保留、`description_truncated is False`；501 字 → 前 500 字、`True`；
  - 以 1 個表情符號（1 個 code point）計為 1 字；
  - 兩列串接後的 `"\n"` 也計入長度；
  - 先去除前後空白再計算（前後各有空白的 500 字不截斷）；
  - `<script>alert(1)</script>`、`<b>粗體</b>`、`**粗體**`、`# 標題`、`[連結](https://example.com)`、`https://example.com` 在 `AnswerCell.description` 中原樣保存，以及經 `to_dict()` 後原樣保存。
- [ ] T022 [US3] 在 `QuestionDescriptions.test.tsx` 新增純文字顯示測試（spec FR-007）：
  - 上述六種內容皆能以 `getByText(原字串)` 完全相同地找到；
  - 「題目敘述」區塊內 `querySelector("script, b, strong, em, h1, a, img")` 為 `null`；
  - `window.alert` 的 spy 未被呼叫；
  - 含 `"\n"` 的敘述元素 `textContent` 保留 `"\n"`，且 `getComputedStyle(el).whiteSpace === "pre-wrap"`；
  - `descriptionTruncated: true` 時顯示「…（已截斷，只顯示前 500 字）」，`false` 時不顯示。
- [ ] T023 [P] [US3] 新增 `frontend/src/features/question-import/noUnsafeHtml.test.ts`：
  - 以 `import source from "./QuestionImportPanel.tsx?raw"` 讀入元件原始碼，斷言不含 `dangerouslySetInnerHTML` 與 `innerHTML`；
  - 讀入 `frontend/package.json`，斷言相依套件中沒有 `marked`、`markdown-it`、`react-markdown`、`remark`、`dompurify`、`sanitize-html`；
  - 若 `?raw` 缺少型別宣告，確認 `frontend/src/vite-env.d.ts` 有 `/// <reference types="vite/client" />`（沒有就新增）。
- [ ] T024 [US3] 確認紅燈（T021 的 501 字案例、T022 的 pre-wrap 與截斷標示預期失敗），然後實作：
  - 在 `backend/app/services/guided_notes_parser.py` 新增 `MAX_DESCRIPTION_LENGTH = 500`；`_description_of` 在串接並去除前後空白後，若 `len(text) > 500` 回傳 `(text[:500], True)`；
  - 在 `QuestionImportPanel.tsx` 的敘述元素加上 `style={{ whiteSpace: "pre-wrap" }}`，並在 `descriptionTruncated` 為真時於敘述後以獨立元素顯示「…（已截斷，只顯示前 500 字）」。
  
  T021–T023 全綠。

**Checkpoint**: 後端與前端測試全綠；`npm run build` 通過。

---

## Phase 6: User Story 4 — 缺少敘述不影響匯入，既有行為不變（P2）

**Goal**: 沒有敘述欄、敘述全空都能匯入成功；學生在「準備中」收不到任何題目資訊；錯誤與匯入鎖不變。

**Independent Test**: 以程式建立的無敘述欄與敘述全空表單經 API 匯入皆回 200；學生連線收到的所有訊息不含任何敘述文字。

- [ ] T025 [P] [US4] 新增 `backend/tests/api/test_question_descriptions_api.py`（依 `backend/tests/conftest.py` 的 `fake_gateway` fixture 方式，改以 `FakeSheetsGateway.from_rows(...)` 提供資料）。以下情況 `POST /api/questions/import` 皆回 200：
  1. 有表頭 `題號｜作答` 但**沒有敘述欄** → 所有 `description == ""`、`descriptionColumn is None`；
  2. 沒有表頭（備援）→ 同上；
  3. 有敘述欄但**敘述全空**（空白或只有空白字元）→ 敘述皆 `""`；
  4. **儲存格只有圖片＝值為空**：Google Sheets 的 `FORMATTED_VALUE` 對只有圖片（含 `=IMAGE()`）的儲存格不回傳文字，
     在假閘道中以該格為 `None`（或該列尾端省略）表示；其敘述為 `""`，匯入成功。
  
  另外確認題數與作答格位置與不考慮敘述時相同，且 `import-status` 的 `importInProgress` 為 `False`。
- [ ] T026 [US4] 在 `backend/tests/ws/test_question_descriptions_ws.py` 新增學生隔離測試（spec FR-012、research D7）：
  - 活動為「準備中」、學生已連線時匯入題組版；
  - 學生連線收到的每則訊息 JSON 序列化後，皆不含任一段敘述文字、`answerCells`、`answerCellDetails`、`學習單!G5`；
  - 學生 token 呼叫 `/api/questions/import-status` 仍回 403。
- [ ] T027 [US4] 執行 T025、T026 的測試。預期在 US1 完成後即通過；若失敗，只修正 `guided_notes_parser.py`，不得新增錯誤代碼（spec FR-015）。
  再執行 `uv run pytest tests/api/test_import_errors.py tests/unit/test_import_in_progress_flag.py tests/unit/test_import_vs_open_answering_race.py -q`，確認錯誤代碼、匯入鎖與互斥行為不變。

**Checkpoint**: 四個 User Story 全部完成，可獨立驗證。

---

## Phase 7: Polish & Cross-Cutting

- [ ] T028 更新 `specs/002-guided-notes-import/samples/README.md`：在預期結果中補上三份範本的敘述欄（題組版 C、單題版 C、格式變化版 B），並加註「由 003 修訂」連回 `specs/003-question-descriptions/contracts/changes-to-002.md` §4-1
- [ ] T029 （在 T028 之後）核對 specs/002 中所有標註「由 003 修訂」的 **10 處**與實作一致，結果寫入 `specs/003-question-descriptions/revision-check.md`（每列：位置、修訂內容、對應程式／測試、一致與否）：
  1. `specs/002-guided-notes-import/spec.md` FR-013；
  2. 同檔 Key Entities「題目（Question）」；
  3. 同檔 Key Entities「作答格（Answer Cell）」；
  4. `specs/002-guided-notes-import/data-model.md` 的 `SheetGrid.text`；
  5. 同檔 `SheetLayout.description_column`；
  6. 同檔 `AnswerCell.description`／`description_truncated`；
  7. 同檔 `ImportSummary` 的 `answer_cell_details` 與 `description_column`；
  8. `specs/002-guided-notes-import/contracts/http-api.md` 的修訂說明；
  9. `specs/002-guided-notes-import/contracts/websocket.md` 的修訂說明；
  10. `specs/002-guided-notes-import/samples/README.md` 的敘述欄說明（T028）。

  以 `grep -rn "由 003 修訂" specs/002-guided-notes-import` 確認：標註只出現在上述 10 處，沒有遺漏或多出的位置（第 6、7 處在表格中各占 2 行，所以 grep 共 12 行）。不一致時修正文件或程式。
- [ ] T030 [P] 新增 `backend/tests/unit/test_question_descriptions_performance.py`（spec SC-008）：
  - 以 `FakeSheetsGateway.from_rows(...)` 產生 100 題的表單（表頭 `題號｜題目｜作答`，每題 1 個作答格，敘述約 100 字，其中 10 題的作答格縱向合併兩列、各列都有敘述）；
  - 用 `time.perf_counter()` 量測 `fetch_snapshot()` ＋ `parse()` ＋ `to_summary().to_dict()` 的總時間；
  - 斷言 **小於 2 秒**：SC-008 的 10 秒預算中，大部分要留給真實 Google 讀取與網路；
  - 同時斷言題數為 100、每題敘述非空。
- [ ] T031 [P] 執行 `backend/tests/api/test_no_secrets_leak.py` 與 `frontend/src/test/noBrowserStorage.test.tsx`，確認仍通過（敘述與收合狀態不涉及金鑰與瀏覽器儲存）
- [ ] T032 **子功能 1、2 其餘測試一行不改且全部通過**的檢查（只看測試檔）：
  - 執行 `git diff --stat main -- "*.test.*" backend/tests frontend/src/test`，範圍是 `*.test.*`、`backend/tests/**`、`frontend/src/test/**`。
    列出的**既有**檔案只能有 `backend/tests/api/test_questions_api.py`，其餘必須是本功能新增的測試檔：
    `test_question_descriptions.py`、`test_question_summary_descriptions.py`、`test_question_descriptions_ws.py`、`test_question_descriptions_api.py`、`test_question_descriptions_performance.py`、`QuestionDescriptions.test.tsx`、`noUnsafeHtml.test.ts`。
  - `git diff main -- backend/tests/api/test_questions_api.py` 只改動 `test_import_success_returns_summary` 中 **T017 的兩個預期值**（`questions`、`layouts`）與其上方註解，沒有其他改動，且仍為 `==` 完全相等比對。
  - 執行 `cd backend; uv run pytest -q`、`cd frontend; npm test`、`cd frontend; npm run build` 全部通過，且既有測試數量與 T001 基準相同（新增的測試另計），結果補記到 `regression-baseline.md`。
- [ ] T033 依 `quickstart.md` §3 建立 `specs/003-question-descriptions/manual-verification.md`：
  - 內容：準備步驟（三份範本＋「敘述邊界」試算表）與 D1–D12 表格，含「計時（秒）」欄；
  - 「實際結果」「計時（秒）」「通過」「執行者／日期」欄**全部留白**；
  - 文件開頭註明「由人執行，不可由 AI 填寫；完成前不可合併 PR」。
- [ ] T034 【由人執行，不可由 AI 填寫】以真實 Google 試算表執行 `specs/003-question-descriptions/manual-verification.md` 的 D1–D12，填寫實際結果、計時、通過與否、執行者與日期。
  **此任務完成前不可合併本分支的 PR**；AI 不得勾選此任務或代填任何結果。
- [ ] T035 圖表與程式碼一致性驗證（constitution 原則 VIII，最後執行）：
  - 依 `quickstart.md` §4 逐項比對 `diagrams/sf2-class.puml`、`diagrams/sf2-sequence.puml`、`diagrams/system-component.puml` 與實作，結果寫入 `specs/003-question-descriptions/diagram-consistency.md`。比對項目：
    - `SheetGrid.text`；
    - `SheetLayout.descriptionColumn`；
    - `AnswerCell.description`／`descriptionTruncated`；
    - `AnswerCellSummary` 與 `QuestionSummary.answerCellDetails`、`LayoutSummary.descriptionColumn`；
    - `isDescriptionHeader`、`findHeader` 回傳敘述欄、`descriptionOf`、`MAX_DESCRIPTION_LENGTH = 500`；
    - 時序圖的 `descriptionOf` 步驟；
    - `questions_updated` 只送老師。
  - 若不一致，以實作符合 spec 為準更新 `.puml`，並執行 `java -jar plantuml.jar "./diagrams/*.puml"` 重新產生 PNG。

---

## Dependencies & Execution Order

- **Setup（T001）** → **Foundational（T002–T004）** → User Stories。
- **US1（T005–T012）**：只依賴 Foundational；是 US3 後端截斷（T024）與 US4（T025–T027）的前提。
- **US2（T013–T020）**：依賴 Foundational。
  - 測試 T013–T017 先寫，T018 確認紅燈，再實作 T019（後端）與 T020（前端）。
  - T017 的預期敘述值需要 US1 完成；後端摘要測試 T013 可與 US1 並行撰寫。
  - 前端（T015、T016、T020）不依賴後端。
- **US3（T021–T024）**：後端部分依賴 US1（T012）；前端部分依賴 US2 的 T020。
- **US4（T025–T027）**：依賴 US1 與 US2 的 T019。
- **Polish**：
  - T028 → T029 依序；T030、T031 可平行；T032 在 T028–T031 之後；
  - T034 由人執行，可與 T035 並行，但 **PR 合併前必須完成**；
  - T035 為最後一個由 AI 執行的任務。

### User Story 完成順序

Foundational → US1（MVP）→ US2 → US3 → US4 → Polish

## Parallel Execution Examples

- **Phase 2**：T003（`spreadsheet.py`）與 T004（`question.py`）檔案不同，可在 T002 寫完後同時進行。
- **US1**：T005–T008 都寫在同一個測試檔，依序撰寫；實作 T010–T012 都在 `guided_notes_parser.py`，依序進行。
- **US2**：T013、T014、T015 可同時進行（三個不同檔案）；T016、T017 接著撰寫；T019 與 T020 在 T018 之後可同時進行（後端／前端不同檔案）。
- **US3**：T023 可與 T021、T022 同時進行。
- **US4**：T025 可與 US3 同時進行（不同檔案）。
- **Polish**：T030 與 T031 可同時進行；T028、T029 依序。

## Implementation Strategy

1. **MVP**：Setup ＋ Foundational ＋ US1。完成後解析器已能取得正確敘述，可用範本與程式建立的表單驗證；畫面與 API 尚未顯示。
2. **增量**：
   - US2 讓老師看到敘述並同步；先完成 T017 的合約預期值修訂當作紅燈，再實作；
   - US3 加上長度上限與純文字顯示的保證；
   - US4 補齊缺少敘述與資訊隔離的回歸測試。
3. 每個 Checkpoint 都執行完整的後端與前端測試，確保子功能 1、2 不退化。
4. 收尾：
   - T028–T033 為一致性、效能、回歸與人工驗證模板；
   - T034 由人完成後才可合併 PR；
   - T035 為最後的圖表一致性驗證。

**總計**：35 個任務（Setup 1、Foundational 3、US1 8、US2 8、US3 4、US4 3、Polish 8）。
