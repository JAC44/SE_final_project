# Quickstart & 驗證指南：子功能 2 — 老師匯入 Guided Notes 題目

介面見 [contracts/http-api.md](./contracts/http-api.md)、[contracts/websocket.md](./contracts/websocket.md)、
[contracts/sheets-gateway.md](./contracts/sheets-gateway.md)；資料規則見 [data-model.md](./data-model.md)。
子功能 1 的啟動方式與示範帳密（`T001`/`T001`，**僅供本機示範使用**）不變，見 `specs/001-login-group-phase-sync/quickstart.md`。

> ⚠️ **貼上的連結必須是原生 Google 試算表**。直接上傳到雲端硬碟的 .xlsx 不能匯入，需先在 Google Sheets 中「檔案 → 另存為 Google 試算表」。

## 1. 一次性設定：服務帳戶（只有人工驗證與實際使用需要；自動測試不需要）

1. 在 Google Cloud 建立專案，啟用 **Google Sheets API** 與 **Google Drive API**。
2. 建立服務帳戶，新增 JSON 金鑰並下載。**把金鑰檔放在 repo 以外的位置**（例如 `C:\Users\<你>\secrets\vibe-quiz-sa.json`），
   不要複製到專案資料夾，也不要貼到任何文件或聊天中。
3. 設定環境變數後啟動後端：

```powershell
$env:GOOGLE_APPLICATION_CREDENTIALS = "C:\path\outside\repo\vibe-quiz-sa.json"; cd backend; uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

4. 前端啟動方式同子功能 1（`cd frontend; npm run dev`）。

## 2. 自動測試（不連網、不需金鑰）

```powershell
cd backend; uv run pytest
```

```powershell
cd frontend; npm test
```

預期：全部通過。後端測試以 `FakeSheetsGateway` 讀取 `samples/*.xlsx` 與程式建立的測試表單，涵蓋：
- 兩份範本的題數與每個作答格位置（題號分別以字串與數字型別各跑一次）；
- 沒有空白列的題組、欄位與表頭文字不同、沒有表頭（備援）、中文數字題號、表頭含「Notes」不誤判；
- 每一類匯入錯誤與「全有或全無」；
- 「匯入進行中」旗標在成功、預期錯誤、非預期例外三種結束後都會解除；
- 改名／開啟搶答與匯入共用 `activity_lock` 的競態；
- 回應與日誌不含金鑰內容。

## 3. 準備人工驗證用的試算表

在 Google 雲端硬碟中準備下列檔案，前三份都要「另存為 Google 試算表」並**以編輯者權限分享給服務帳戶 email**（匯入畫面上可複製）：

| 代號 | 來源 | 預期 |
|------|------|------|
| S-組 | `samples/軟工期末專案_題組_範例.xlsx` | 4 題、6 個作答格（見 data-model「預期辨識結果」） |
| S-單 | `samples/軟工期末專案_單題_範例.xlsx` | 6 題、6 個作答格 |
| S-變 | `samples/軟工期末專案_格式變化_測試.xlsx`（實作階段產生） | 依該檔說明（作答欄 E、表頭「題次／答案」、題號 `Q1`…） |
| S-檢 | S-單 的副本，**只給服務帳戶「檢視者」權限** | `EDIT_PERMISSION_REQUIRED` |
| S-私 | S-單 的副本，**不分享給服務帳戶** | `NO_ACCESS` |
| S-空 | 新的空白 Google 試算表，分享給服務帳戶 | `NO_QUESTIONS_FOUND` |
| X-xlsx | 直接上傳、未轉換的 .xlsx | `NOT_A_SPREADSHEET` |

## 4. 人工驗證步驟

每步記錄通過／失敗、執行者、日期與備註於 `specs/002-guided-notes-import/manual-verification.md`。T1、T2 為兩個老師分頁。

| # | 操作 | 預期結果 | 對應 |
|---|------|----------|------|
| M1 | 不設定 `GOOGLE_APPLICATION_CREDENTIALS` 啟動後端，T1 登入 | 匯入區顯示「尚未設定服務帳戶金鑰，無法匯入」與設定方式，匯入按鈕停用；組別管理、學生加入正常 | US3、FR-024 |
| M2 | 設定金鑰後重啟，T1、T2 登入 | 匯入區顯示服務帳戶 email；按「複製」後貼到記事本內容相同 | US3、SC-007 |
| M3 | T1 按「開啟搶答」 | 顯示「尚未匯入題目，無法開啟搶答」 | FR-021 |
| M4 | T1 貼上 S-組 的完整連結並匯入 | 10 秒內顯示 4 題、作答格數 2、2、1、1；T2 在 2 秒內也更新 | US1、SC-001、SC-003、FR-020 |
| M5 | T1 展開「辨識細節」 | 題 1 `學習單!G5`、`學習單!G6`…題 4 `學習單!G13`；版面：表頭列 4、題號欄 B、作答欄 G、依表頭 | FR-015 |
| M6 | T1 只貼 S-單 的試算表 ID 匯入 | 6 題各 1 格；S-組 的題目完全消失 | US1-2、US4、FR-019 |
| M7 | 匯入 S-變 | 依該檔說明的題數與作答格位置完全正確 | SC-002 |
| M8 | 依序匯入 `abc`、S-私、S-檢、S-空、X-xlsx | 各自顯示不同訊息（連結格式不正確／沒有存取權限＋email／需要編輯權限＋email／找不到題號／不是 Google 試算表）；每次失敗後題號清單仍為 M7 的結果 | US2、SC-004 |
| M9 | 拔掉網路線（或關閉 Wi-Fi）後匯入 S-單 | 顯示「暫時無法連線到 Google Sheets，請稍後再試」，題庫不變 | US2-9 |
| M10 | T1 按匯入後立刻在 T2 匯入另一份 | T2 立即顯示「已有匯入正在進行，請稍候」；T1 完成後題庫為 T1 的結果；之後 T2 再匯入可正常執行 | FR-003a |
| M11 | 以學生分頁在瀏覽器主控台呼叫 `GET /api/questions/import-status` | 403 `FORBIDDEN`；學生畫面在整個過程中看不到任何題號 | FR-001、FR-020 |
| M12 | T1 按「開啟搶答」 | 成功進入「搶答中」；匯入按鈕停用，直接呼叫匯入 API 回 `PHASE_LOCKED`「只有在「準備中」才能匯入題目」 | FR-002、FR-021、US4-3 |
| M13 | 檢查 repo（`git log -p` 搜尋 `private_key`、`BEGIN PRIVATE KEY`）與後端主控台輸出 | 0 筆 | SC-006、FR-025 |

## 5. 程式碼與圖表一致性檢查（constitution 原則 VIII）

實作完成後逐項確認，結果記錄於 `specs/002-guided-notes-import/diagram-consistency.md`：

- [ ] `sf2-class.puml` 每個類別都有對應程式（`SpreadsheetRef`、`SpreadsheetSnapshot`、`SheetGrid`、`GridRange`、`ServiceAccountConfig`、
      `SheetsGateway`（Protocol）與 `GoogleSheetsGateway`、`GuidedNotesParser`、`ParseResult`、`SheetLayout`、`Question`、`AnswerCell`、`GuidedNotesImport`、
      `ImportSummary`、`QuestionBank`、`GuidedNotesImportService`、`ServiceAccountInfo`、`ImportError`／`ImportErrorCode`），方法名稱一致（snake_case 對應）。
- [ ] `QuestionBank` 實作 `QuestionCountProvider`，`AppState.question_count_provider` 指向題庫；`VIBE_DEV_QUESTION_COUNT` 已完全移除。
- [ ] `sf2-sequence.puml` 五段流程與實作順序一致：旗標檢查 → 前置確認準備中 → 金鑰 → 連結 → 讀取（不持鎖）→ 編輯權限 → 解析 →
      取得 `activity_lock` 再確認 → 取代 → 釋放 → 通知老師 → `finally` 解除旗標。
- [ ] `system-component.puml` 子功能 2 的組件與相依方向一致（含 Google Sheets API、Google Drive API、本機金鑰檔）。
