# Research: 子功能 2 補充 — 匯入題目敘述（純文字）

本文件記錄 plan 階段的技術決定。沿用子功能 2 的 research（`specs/002-guided-notes-import/research.md` R1–R13），只列新增或改變的部分。
技術棧不變：前端 React（Vite + TypeScript、Vitest + Testing Library）、後端 Python FastAPI（uv、pytest）、記憶體儲存。不新增任何相依套件。

## D1. 敘述欄辨識（spec FR-002、FR-003）

- **Decision**：
  - 保留 `classify_header(text)`，行為不變（回傳 `"number"`、`"answer"` 或 `None`），子功能 2 的表頭列、題號欄、作答欄辨識完全不受影響。
  - 新增 `is_description_header(text) -> bool`：
    1. 去除所有空白後長度須介於 1～10（與子功能 2 `MAX_HEADER_LENGTH` 相同）；
    2. 若此格符合題號類或作答類任一關鍵字（包含兩類都符合、被子功能 2 拒絕的格子）→ `False`；
    3. 中文關鍵字以「包含」比對：`題目`、`題幹`、`敘述`、`問題`（`題目敘述`、`題目內容` 已被 `題目` 涵蓋）；
    4. 英文關鍵字以單字比對（不分大小寫）：`(?<![A-Za-z])(?:Question|Description|Prompt|Stem)(?![A-Za-z])`，所以 `Questions`、`Stems` 不符合；
       `Question No` 因符合題號類而在第 2 步排除。
  - 比對對象是 `SheetGrid.cell()`（已做 NFKC），因此全形英文字母視同半形，與子功能 2 一致。
  - `_SheetParser.find_header()` 找到表頭列、題號欄、作答欄後，再於**同一列**、`number_col + 1 … answer_col - 1` 由左到右找第一個 `is_description_header` 為真的格子，
    該格所在欄即敘述欄。合併表頭的內容只在左上角，所以自然取到合併範圍最左側的欄。找不到 → `None`。
  - 以備援規則辨識（`find_fallback`）的工作表一律 `description_column = None`。
  - 敘述欄只在題號欄與作答欄之間找，所以敘述表頭格的存在不會改變 `find_header` 的回傳值（既有三個值），也不影響備援判斷。
- **Rationale**：把新規則放在新函式，`classify_header` 的既有測試（含 `Notes`、`答題`、兩類兼具的格子）不必修改；表頭列的選擇條件不變，保證 spec FR-003。
- **Alternatives considered**：
  - 擴充 `classify_header` 回傳 `"description"`：會改變既有函式的語意，被 `find_header` 的題號／作答判斷誤用的風險較高，不採用。
  - 在整列找敘述表頭（不限兩欄之間）：spec Assumptions 已決定只在兩欄之間找。

## D2. 敘述的串接規則（spec FR-004）

- **Decision**：新增私有方法 `_SheetParser._description_of(answer_row, answer_col, description_col) -> tuple[str, bool]`，在建立每個 `AnswerCell` 時呼叫：
  1. 涵蓋列：作答格左上角為縱向合併 `m` 的左上角時，涵蓋 `m.start_row … m.end_row - 1`；否則只有 `answer_row`。
  2. 依列順序，對每列的 `(row, description_col)`：若在合併範圍內，來源為該合併的左上角，否則為自身；同一來源只取一次（`seen` 集合）。
  3. 取來源的顯示文字（D3），去除前後空白後非空才收集。
  4. 以 `"\n"` 串接，再去除整體前後空白，最後依 D4 截斷。
  5. `description_col is None` → `("", False)`。
- **Rationale**：完全依 spec「作答格所涵蓋的列範圍」；不讀取涵蓋範圍以外的列；同一合併只取左上角一次，避免縱向合併的敘述重複。
- **Alternatives considered**：取題號涵蓋範圍內的全部敘述：會讓題組的兩個小題拿到相同的敘述，違反 spec FR-001。

## D3. 敘述的顯示文字不做 NFKC

- **Decision**：在 `SheetGrid` 新增 `text(r, c) -> str`，回傳**不做 NFKC** 的顯示文字：
  - `None` → `""`；數字沿用 `normalize_cell` 的數字規則（`1.0` → `"1"`）；
  - 字串：`"\r\n"` 與 `"\r"` 統一為 `"\n"`，不做 Unicode 正規化（是否去除前後空白由 D2 處理）。

  `cell()` 維持原樣（NFKC ＋ strip），繼續給題號、表頭與列分類使用。
- **Rationale**：`cell()` 的 NFKC 會把敘述中的全形標點改寫（例如 `，` → `,`、`？` → `?`、`（` → `(`），導致畫面上的敘述和試算表不一致，也會讓範本的預期敘述比對失敗。
  題號辨識仍需要 NFKC（全形數字視同半形），所以兩者分開。
- **Alternatives considered**：直接把 `cell()` 改成不做 NFKC：會破壞子功能 2 的題號與表頭辨識。

## D4. 敘述長度上限與截斷標示（spec FR-008）

- **Decision**：
  - `MAX_DESCRIPTION_LENGTH = 500`（以 Python `str` 的字元數，也就是 Unicode code point 計算；定義在 `guided_notes_parser.py`）。
  - 串接並去除前後空白後超過 500 字：保留前 500 字，`description_truncated = True`；剛好 500 字不截斷。
  - 儲存的 `description` 不加任何標記字元；畫面在敘述後另以獨立元素顯示「…（已截斷，只顯示前 500 字）」。
- **Rationale**：
  - 兩份助教範本最長的敘述約 70 字，500 字足以容納數段文字的題目，又能限制最壞情況的資料量：200 題 × 每題數個作答格 × 500 字，仍在數十萬字以內，HTTP 與 WebSocket 都可接受。
  - 以字元數而非位元組數計算，中英文的上限一致，也與 JavaScript 的顯示長度相近（只有罕見的補充平面字元，例如部分表情符號，在 JS 算 2）。
  - 標記不混進文字本身，子功能 3＋4 取用敘述時不必再剝除標記。
- **Alternatives considered**：
  - 1000 字：老師確認畫面過長，且題目敘述通常不會這麼長。
  - 不設上限：違反 spec FR-008。
  - 截斷後在文字尾端加「…」：會改變資料本身，不採用。

## D5. 合約變更方式：新增欄位，不改既有欄位（對 specs/002 的修訂）

- **Decision**：
  - `QuestionSummary` 保留 `answerCells: string[]`，新增 `answerCellDetails: AnswerCellSummary[]`
    （`{cell, description, descriptionTruncated}`，`cell` 為 `工作表!儲存格`，順序與長度與 `answerCells` 相同）。
  - `LayoutSummary` 新增 `descriptionColumn: string | null`（欄字母；沒有敘述欄為 `null`）。
  - 後端永遠送出新欄位；前端型別把兩個新欄位宣告為**可省略**（`?:`），缺少時視同沒有敘述（顯示「（無題目敘述）」與「未找到敘述欄」）。
  - `questions_updated` 的 `summary` 與 HTTP 的 `ImportSummary` 共用同一個 `to_dict()`，兩者同時取得新欄位。
- **Rationale**：
  - 新增欄位對既有的使用方式相容：子功能 2 前端顯示作答格位置的程式與測試不必修改。
  - 子功能 2 只有 `backend/tests/api/test_questions_api.py` 以完全相等比對 `questions` 與 `layouts`；這兩個預期值是合約本身，**必須**隨合約修訂加入新欄位。
    除此之外，子功能 1、2 的既有測試一律不修改且必須全部通過（見 D8）。
  - 前端新欄位設為可省略，使既有測試中手寫的 `ImportSummary` 範例資料不需修改仍能通過型別檢查（`tsc --noEmit`）。
- **Alternatives considered**：
  - 把 `answerCells` 改成物件陣列：語意較乾淨，但會破壞子功能 2 的前端顯示與更多既有測試。
  - 與 `answerCells` 平行的 `descriptions: string[]`：要靠索引對齊，容易出錯；`answerCellDetails` 自帶 `cell`，可獨立閱讀。

## D6. 前端純文字顯示（spec FR-007）

- **Decision**：
  - `QuestionImportPanel` 的 `ImportedSummary` 新增「題目敘述」區塊（`aria-label="題目敘述"`）：每題一個 `<details open>`，
    `<summary>` 為「題號 {number} 的敘述」，內容依題內順序列出每個作答格：「第 {i} 格（{工作表!儲存格}）」以及敘述。
  - 敘述以 React 文字節點輸出：`<p className="question-description" style={{ whiteSpace: "pre-wrap" }}>{description}</p>`；
    React 會跳脫 `<`、`>`、`&`，所以 `<script>`、`<b>` 只會是文字。
  - **禁止** `dangerouslySetInnerHTML`、`innerHTML`，也不引入任何 Markdown 或 HTML 解析套件；網址不轉成 `<a>`。
  - 空敘述顯示「（無題目敘述）」；`descriptionTruncated` 為真時，在敘述後顯示「…（已截斷，只顯示前 500 字）」。
  - 「辨識細節」的版面說明在原字串後加上「、敘述欄 {C}」或「、未找到敘述欄」；原有字串前段不變，既有測試的部分比對仍成立。
  - 收合狀態只存在元件 state／`<details>` 本身，不寫入任何瀏覽器儲存（子功能 1 的 `noBrowserStorage` 測試持續有效）。
- **Rationale**：React 預設的文字跳脫就是最可靠的防護；`white-space: pre-wrap` 保留換行而不需要把 `\n` 轉成 `<br>`。
  預設展開符合 spec Assumptions；把題號清單和敘述區塊分開，既有的「題號 1：2 個作答格」文字比對不受影響。
- **測試**：
  - 渲染含 `<script>alert(1)</script>`、`<b>粗體</b>`、`**粗體**`、`# 標題`、`[連結](https://example.com)`、`https://example.com` 的敘述，
    斷言畫面上能以完全相同的文字找到，且題目敘述區塊內沒有 `script`、`b`、`strong`、`em`、`h1`、`a`、`img` 元素。
  - 敘述含 `\n` 時，元素的 `textContent` 保留 `\n`，且樣式為 `pre-wrap`。
  - 以 Vite 的 `?raw` 匯入 `QuestionImportPanel.tsx` 原始碼，斷言不含 `dangerouslySetInnerHTML` 與 `innerHTML`。
- **Alternatives considered**：用 DOMPurify 清理後以 HTML 顯示：仍是渲染 HTML，違反「不渲染任何標籤」；而且增加相依套件。

## D7. 資訊隔離（spec FR-012）

- **Decision**：不新增任何學生可取得題目的路徑。`questions_updated` 仍只送老師（`PhaseBroadcaster.broadcast_questions_updated`），
  學生 `snapshot` 與學生 API 不變。新增測試：匯入含敘述的題目後，學生連線收到的所有訊息序列化後，不含任一段敘述文字、題號清單或作答格位置。
- **Rationale**：敘述何時給學生由子功能 3＋4 決定；本補充只確保「準備中」不外洩。

## D8. 測試資料與既有測試

- **Decision**：
  - 三份既有範本（`specs/002-guided-notes-import/samples/`）不修改；在新測試檔中為它們加入**含敘述**的預期結果（spec User Story 1 情境 1–3），
    分別以 `numbers="string"` 與 `numbers="number"` 兩種假版資料執行。
  - 其他情況以程式建立（沿用 `FakeSheetsGateway.from_rows` 與測試輔助函式 `snapshot_of_rows`，不新增 .xlsx）：
    1. 有表頭但沒有敘述表頭 → 敘述全空、`description_column = None`；
    2. 備援辨識（沒有表頭）→ 敘述全空；
    3. 有敘述欄但敘述全空（含只有空白）→ 敘述全空，匯入成功；
    4. 作答格縱向合併跨兩列（`G5:G6`）、敘述 `C5`、`C6` 各一段 → `"C5 內容\nC6 內容"`；
    5. 敘述欄縱向合併（`C5:C6`）、作答格 `G5`、`G6` 各自 → 兩格敘述相同（皆為 `C5` 內容）；作答格 `G5:G6` 縱向合併且敘述 `C5:C6` 合併 → 只取一次；
    6. 敘述為橫向合併 `C5:F5` → 取 `C5`；
    7. 敘述含 `<script>`、`<b>`、Markdown、網址、全形標點、`\r\n` → 後端原樣保存（只把 `\r\n` 轉為 `\n`）；
    8. 長度 500 不截斷、501 截斷為 500 並標記；
    9. 敘述表頭關鍵字：`題目`、`題幹`、`題目敘述`、`問題`、`Question`、`description`、`Prompt`、`STEM` 辨識成功；`Questions`、`題目編號`（題號類）、`Question No`（題號類）、
       超過 10 字、位於題號欄左側或作答欄右側的表頭 → 不是敘述欄；
    10. 加入敘述表頭不改變子功能 2 的表頭列、題號欄、作答欄與作答格（以既有的備援與表頭案例資料加上敘述欄驗證）。
  - 子功能 1、2 既有測試：除 D5 所述 `test_questions_api.py` 兩個完全相等的預期值（加入新欄位，並在旁註記「由 003 修訂」）外，**不修改**，且必須全部通過。
- **Rationale**：程式建立的表單可精準覆蓋邊界情況，不必維護更多二進位檔；範本只用來驗證真實版面。

## D9. 人工驗證

- **Decision**：`quickstart.md` 只提供真實 Google 試算表的人工驗證**模板**（步驟、預期結果、空白的結果欄），由人執行與填寫，AI 不代填。
  上傳範本後，需在 Google 試算表中自行加入一個「縱向合併作答格、敘述兩列」與「敘述含 `<script>`」的工作表，用來驗證真實 API 的換行與顯示。
