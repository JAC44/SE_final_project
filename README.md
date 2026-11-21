# Vibe Coding 課堂搶答系統

課堂搶答系統：老師登入後管理組別並切換活動階段，學生以組別代碼加入，所有分頁即時同步階段。
目前完成**子功能 1**（登入、組別加入與活動階段同步）；題目匯入（子功能 2）、搶答流程（3）、結果確認（4）、匯出（5）尚未實作。

- 前端：React + TypeScript（Vite）
- 後端：Python FastAPI（Uvicorn），狀態全部存在記憶體，重啟即清空
- 設計文件：[`specs/001-login-group-phase-sync/`](./specs/001-login-group-phase-sync/)、圖表在 [`diagrams/`](./diagrams/)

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

## 示範題目數（`VIBE_DEV_QUESTION_COUNT`）

子功能 2 完成前系統沒有題庫，題目數固定為 0，因此「開啟搶答」會被拒絕（「尚未匯入題目，無法開啟搶答」）。
要驗證開啟成功的情境，啟動後端前設定這個環境變數（值必須是整數，大於 0 才能開啟）：

```powershell
cd backend
$env:VIBE_DEV_QUESTION_COUNT = "3"
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

它只是啟動時讀取的環境變數：沒有測試用端點、不寫入任何檔案、不設定時行為與正式系統相同（題目數 0）。
**子功能 2 完成後會移除此環境變數與 `FixedQuestionCountProvider`**，改由題庫提供題目數。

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
