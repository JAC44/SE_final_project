# Quickstart: 子功能 2 補充 — 匯入題目敘述

環境、服務帳戶與啟動方式沿用 `specs/002-guided-notes-import/quickstart.md`（金鑰路徑由 `GOOGLE_APPLICATION_CREDENTIALS` 指定，不進 repo）。

## 1. 自動測試

```powershell
cd backend; uv run pytest
```

```powershell
cd frontend; npm test
```

```powershell
cd frontend; npm run build
```

預期：

- 子功能 1、2 既有測試全部通過（只有 `test_questions_api.py` 的兩個預期值依 [contracts/changes-to-002.md](./contracts/changes-to-002.md) §6 修訂，tasks T017）；
- 新增的後端測試涵蓋 research D8 的 10 類情況，另有 100 題解析＋摘要 < 2 秒的效能測試（SC-008，tasks T030）；
- 新增的前端測試涵蓋 research D6（`<script>`、`<b>`、Markdown、網址原樣顯示，換行保留，收合，「（無題目敘述）」，截斷標示，原始碼不含 `dangerouslySetInnerHTML`）；
- `npm run build` 的型別檢查通過（既有測試的範例資料不需修改）。

## 2. 手動檢查（本機，假資料可用時）

1. 以老師登入兩個分頁，在其中一個匯入題組版範本。
2. 確認「題目敘述」區塊中題號 1 列出第 1 格（學習單!G5）與第 2 格（學習單!G6）各自的敘述，另一分頁 2 秒內同步。
3. 收合題號 1 的敘述，再展開；重新整理後敘述仍由 `import-status` 載入。

## 3. 真實 Google 試算表人工驗證（模板：由人執行與填寫，AI 不代填）

準備：

- 將三份範本上傳到 Google 雲端硬碟並轉成 Google 試算表，分享給服務帳戶（編輯者）；
- 另建一份試算表「敘述邊界」：表頭「題號／題目／作答」；
  - 題 1 的作答格 `D2:D3` 縱向合併，`B2`、`B3` 各一段敘述；
  - 題 2 的敘述含 `<script>alert(1)</script>`、`<b>粗體</b>`、`**粗體**`、一個網址，並在儲存格內換行（Alt+Enter）；
  - 題 3 的敘述空白；
  - 題 4 的敘述超過 500 字。

| # | 步驟 | 預期結果 | 實際結果 | 計時（秒；D1：按下匯入到顯示敘述，D9：另一分頁同步） | 通過（是/否） | 執行者／日期 |
|---|------|----------|----------|------------|---------------|--------------|
| D1 | 匯入題組版 | 4 題、6 格；G5、G6 的敘述分別是 C5、C6 的原文（全形標點不變）；從按下「匯入」到畫面顯示敘述 ≤ 10 秒（SC-008） | |  | | |
| D2 | 匯入單題版 | 6 題、6 格；每格敘述為同列 C 欄（C:F 合併）原文 | | — | | |
| D3 | 匯入格式變化版 | 3 題；E3←B3、E4←B4、E5←B5、E6←B6；「辨識細節」顯示敘述欄 B | | — | | |
| D4 | 匯入「敘述邊界」題 1 | 敘述為兩段以換行串接，畫面分兩行顯示 | | — | | |
| D5 | 「敘述邊界」題 2 | 標籤、Markdown、網址皆逐字顯示；無彈出視窗、無粗體、無可點連結；換行保留 | | — | | |
| D6 | 「敘述邊界」題 3 | 顯示「（無題目敘述）」，匯入成功 | | — | | |
| D7 | 「敘述邊界」題 4 | 顯示前 500 字與「…（已截斷，只顯示前 500 字）」 | | — | | |
| D8 | 刪除一份試算表的「題目」表頭後匯入 | 匯入成功、題數與作答格不變；全部顯示「（無題目敘述）」；「辨識細節」顯示「未找到敘述欄」 | | — | | |
| D9 | 兩個老師分頁 | 一個分頁匯入後，另一分頁 2 秒內顯示相同敘述 | |  | | |
| D10 | 學生分頁（準備中） | 匯入後學生畫面與開發者工具的 WebSocket 訊息中都沒有題號、作答格或敘述 | | — | | |
| D11 | 收合／展開 | 每題敘述可收合與展開，預設展開 | | — | | |
| D12 | 錯誤情境回歸（未分享、錯誤連結、只有檢視權限） | 錯誤訊息與子功能 2 相同，題庫不變 | | — | | |

## 4. 圖表與程式碼一致性檢查（實作完成後）

| 圖中元素 | 程式位置 | 一致（是/否） |
|----------|----------|---------------|
| `SheetGrid.text()` | `backend/app/domain/spreadsheet.py` | |
| `SheetLayout.descriptionColumn` | `backend/app/domain/question.py` | |
| `AnswerCell.description`、`descriptionTruncated` | 同上 | |
| `AnswerCellSummary`、`QuestionSummary.answerCellDetails`、`LayoutSummary.descriptionColumn` | 同上 | |
| `GuidedNotesParser.isDescriptionHeader`、`findHeader`（含敘述欄）、`descriptionOf`、上限 500 | `backend/app/services/guided_notes_parser.py` | |
| 時序圖 `descriptionOf` 步驟與純文字顯示 | 解析器與 `QuestionImportPanel.tsx` | |
| `questions_updated` 只送老師 | `backend/app/services/broadcaster.py`（不變） | |
