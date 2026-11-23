# Vibe Coding 課堂搶答系統

課堂搶答系統：老師登入後管理組別並切換活動階段，學生以組別代碼加入，所有分頁即時同步階段。
目前完成**子功能 1**（登入、組別加入與活動階段同步）與**子功能 2**（老師直接從 Google 試算表匯入 Guided Notes 題目）；
搶答流程（3）、結果確認（4）、匯出（5）尚未實作。

- 前端：React + TypeScript（Vite）
- 後端：Python FastAPI（Uvicorn），狀態全部存在記憶體，重啟即清空
- 設計文件：[`specs/001-login-group-phase-sync/`](./specs/001-login-group-phase-sync/)、
  [`specs/002-guided-notes-import/`](./specs/002-guided-notes-import/)，圖表在 [`diagrams/`](./diagrams/)

## 啟動

需要 Python 3.12+、[uv](https://docs.astral.sh/uv/)、Node.js 20+。

後端（終端機 1）：

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

前端（終端機 2）：

```powershell
cd frontend
npm install
npm run dev
```

開啟 <http://localhost:5173/>（學生加入）與 <http://localhost:5173/teacher>（老師登入）。
每個瀏覽器分頁都是獨立身分（不使用 Cookie 或瀏覽器儲存），可開多個分頁模擬老師與各組學生。

## 示範帳密

老師帳號 `T001`、密碼 `T001`。**僅供本機示範使用，不得用於任何實際環境。**

## 匯入題目（子功能 2）：Google 服務帳戶設定

老師在「準備中」貼上 Google 試算表的連結或試算表 ID，系統以**服務帳戶**直接讀取線上試算表，辨識題號與作答格。
不使用 Cookie、不需要老師登入 Google；系統不讀取 .xlsx 檔。**沒有匯入題目就不能開啟搶答。**

> ⚠️ **貼上的連結必須是原生 Google 試算表，不是上傳的 .xlsx。** 直接上傳到雲端硬碟的 .xlsx 無法匯入
> （會顯示「此檔案不是 Google 試算表」）。請先在 Google Sheets 開啟該檔案，選「檔案 → 另存為 Google 試算表」，再貼上新試算表的連結。

一次性設定（只有實際匯入需要；自動測試不需要金鑰、不連網）：

1. 在 [Google Cloud Console](https://console.cloud.google.com/) 建立專案，並在「API 和服務」中啟用 **Google Sheets API** 與 **Google Drive API**
   （Drive API 只用來確認服務帳戶有編輯權限與檔案類型）。
2. 建立**服務帳戶**，新增 JSON 金鑰並下載。**把金鑰檔放在 repo 以外的位置**（例如 `C:\Users\<你>\secrets\vibe-quiz-sa.json`），
   不要複製到專案資料夾，也不要貼到文件、聊天或 commit 中。
3. 設定環境變數 `GOOGLE_APPLICATION_CREDENTIALS` 為金鑰檔路徑後啟動後端（設定變更需重新啟動）：

```powershell
$env:GOOGLE_APPLICATION_CREDENTIALS = "C:\path\outside\repo\vibe-quiz-sa.json"
cd backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

未設定（或檔案不存在、內容無效）時系統照常啟動，匯入區會顯示「尚未設定服務帳戶金鑰，無法匯入」與設定方式，匯入按鈕停用；
登入、組別管理與階段切換不受影響。

匯入操作：

1. 老師登入後，在控制台「匯入題目」區找到**服務帳戶 email**，按「複製」。
2. 在 Google 試算表按「共用」，把該 email 加為**編輯者**（只有檢視權限無法匯入，因為之後要寫回答案）。
3. 複製試算表網址（或單獨的試算表 ID），貼到「試算表連結或 ID」，按「匯入」。
4. 成功後顯示題數、作答格總數與題號清單；「辨識細節」可展開查看每個作答格位置與辨識到的表頭列、題號欄、作答欄。
   失敗時會顯示原因（例如沒有分享給服務帳戶、找不到題號、題號重複），題庫維持匯入前的狀態。
5. 只有「準備中」可以匯入或重新匯入；重新匯入會完全取代舊題目。開啟搶答後匯入按鈕停用。

金鑰檔路徑已被 `.gitignore` 的樣式（`secrets/`、`*service-account*.json`、`*-credentials.json`）涵蓋；請勿提交任何金鑰。

## 測試

```powershell
cd backend
uv run pytest
```

```powershell
cd frontend
npm test
```

人工驗證步驟與記錄見 [`specs/001-login-group-phase-sync/quickstart.md`](./specs/001-login-group-phase-sync/quickstart.md) 與
[`manual-verification.md`](./specs/001-login-group-phase-sync/manual-verification.md)。

## 圖表

PlantUML 原始檔在 `diagrams/`。`plantuml.jar` 不進 repo；下載後放在專案根目錄，需要 Java 與 Graphviz，重新產生 PNG：

```powershell
java -jar plantuml.jar "./diagrams/*.puml"
```
