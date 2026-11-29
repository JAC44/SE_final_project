# Vibe Coding 課堂搶答系統

課堂搶答系統：老師登入後管理組別並切換活動階段，學生以組別代碼加入，所有分頁即時同步階段。
**5 個子功能（編號依 [`docs/feature-breakdown.md`](./docs/feature-breakdown.md)）已全部完成並合併**：

1. 子功能 1：登入、組別加入與活動階段同步
2. 子功能 2：老師直接從 Google 試算表匯入 Guided Notes 題目
3. 子功能 2 補充：題目敘述匯入
4. 子功能 3＋4：搶答與結果確認
5. 子功能 5：結果匯出（CSV、寫回 Guided Notes）與重新開始

子功能 1 的人工驗證（任務 T072、T073）尚未執行。

- 前端：React + TypeScript（Vite）
- 後端：Python FastAPI（Uvicorn），狀態全部存在記憶體，重啟即清空

## 文件

| 子功能 | spec 資料夾 | 設計文件 | 人工驗證紀錄 |
|--------|-------------|----------|--------------|
| 1 登入、組別、階段同步 | `specs/001-login-group-phase-sync` | [`specs/001-login-group-phase-sync/`](./specs/001-login-group-phase-sync/) | [`manual-verification.md`](./specs/001-login-group-phase-sync/manual-verification.md)（T072、T073 尚未執行） |
| 2 Guided Notes 匯入 | `specs/002-guided-notes-import` | [`specs/002-guided-notes-import/`](./specs/002-guided-notes-import/) | [`manual-verification.md`](./specs/002-guided-notes-import/manual-verification.md) |
| 2 補充 題目敘述匯入 | `specs/003-question-descriptions` | [`specs/003-question-descriptions/`](./specs/003-question-descriptions/) | [`manual-verification.md`](./specs/003-question-descriptions/manual-verification.md) |
| 3＋4 搶答與結果確認 | `specs/004-answering-and-results` | [`specs/004-answering-and-results/`](./specs/004-answering-and-results/) | [`manual-verification.md`](./specs/004-answering-and-results/manual-verification.md) |
| 5 結果匯出與重新開始 | `specs/005-export-and-restart` | [`specs/005-export-and-restart/`](./specs/005-export-and-restart/) | [`manual-verification.md`](./specs/005-export-and-restart/manual-verification.md) |

- [`docs/feature-breakdown.md`](./docs/feature-breakdown.md)：系統簡介與五個子功能的拆分、依賴關係與驗證方式。
- [`diagrams/`](./diagrams/)：各子功能的 PlantUML 類別圖、時序圖（`.puml` 原始檔與 `.png`）與 `system-component` 系統元件圖。
- 專案原則：[`.specify/memory/constitution.md`](./.specify/memory/constitution.md)。

## 啟動

**最低需求**（依 `backend/pyproject.toml` 的 `requires-python`，前端沒有宣告 `engines`）：Python 3.12 以上、[uv](https://docs.astral.sh/uv/)、Node.js 與 npm（較新的版本；前端依賴 React 19、Vite 8、Vitest 5、TypeScript 7）。

**已驗證環境**：Windows 10、Python 3.14.7、uv 0.13.1、Node.js 24.22.0、npm 11.19.1；後端 FastAPI 0.165.0（依 `backend/uv.lock`）。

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

## 功能操作說明

活動階段依序為「準備中 → 搶答中 → 已結束 → 結果已公布」，所有分頁即時同步。

**老師匯入題目**（準備中）
1. 登入後在控制台建立組別，學生用組別代碼加入。
2. 在「匯入題目」貼上 Google 試算表連結或 ID，按「匯入」；成功後顯示題數與作答格。
3. 可重新匯入（完全取代舊題目）；沒有題目不能開啟搶答。匯入時會一併讀取各作答格的題目敘述；準備中只有老師看得到題目與敘述（確認畫面可收合，沒有敘述時顯示「（無題目敘述）」），學生收不到任何題目資訊。敘述一律以純文字顯示（保留換行，標籤與網址逐字顯示，過長會截斷並標示）。

**開啟與結束搶答**
1. 準備中且已匯入題目時，老師按「開啟搶答」，學生收到題號、題目敘述與各題作答格數（搶答中才加入的學生也是）。
2. 老師按「結束搶答」，之後學生不能再送出。

**學生作答**
1. 學生用組別代碼加入，搶答中看到題目並作答。
2. 一題有多個作答格（題組）時，**整題一次送出**，不能只送其中一格。
3. 每個作答格最多 **200 字**（去除前後空白後以字元計）；超過會拒絕並指出是哪一格。
4. **每組每題只能送出一次**，送出後不可撤回或修改；每格不可空白（同題組內任一格不合格，整題被拒絕）。

**結果確認與公布**
1. 搶答結束後，學生只看到「老師確認中」；老師看到每題的送出順序與各組答案，預設由順位 1 的組別勝出，沒人送出的題預設「無人答對」。
2. 老師可為每題（整題判定一次）改選其他有送出的組別，或標記「無人答對」，每次改動前會先確認。
3. 按「公布結果」後，所有人看到每題敘述、勝出組、各組答案與順位；公布後不可再改。

**匯出 CSV**（結果已公布）
1. 老師按「匯出 CSV」，下載 `搶答結果_YYYYMMDD-HHmmss.csv`（UTF-8 含 BOM，Excel 可直接開啟中文）。
2. 欄位：題號、組別、作答格序號、答案、搶答順位、是否勝出、本題判定。
3. 以 `=`、`+`、`-`、`@` 開頭的答案會加單引號避免被當成公式；`001`、`1/2` 這類 Excel 會誤轉型的答案也會加單引號。

**寫回 Guided Notes**（結果已公布）
1. 老師按「寫回 Guided Notes」，先看到確認畫面：將寫入的格、將被覆蓋的格與目前內容、無人答對而不寫入的題。
2. 確認後把勝出組別的答案寫進試算表對應的作答格；取消則試算表完全不變。
3. 服務帳戶必須是該試算表的**編輯者**；沒有權限、試算表版面已改變或已有寫回進行中時，會顯示錯誤且不寫入。

**重新開始**
1. 只在「已結束」與「結果已公布」開放；準備中與搶答中不可用。
2. 確認後回到「準備中」，清空題庫、作答與結果；**保留組別與學生身分**，學生不需要重新加入。
3. 之後老師可再匯入題目開始下一場。

## 助教測試指南（用自己的 Guided Notes 測試）

匯入題目與寫回都需要 Google 服務帳戶金鑰，**金鑰不在 repo 中**。請先取得金鑰檔，兩種方式擇一：

- **(a) 自行建立服務帳戶**：依下一節「Google 服務帳戶設定」的步驟 1～3 建立服務帳戶與 JSON 金鑰，並設定 `GOOGLE_APPLICATION_CREDENTIALS`。
- **(b) 由組員提供金鑰檔**：只透過課程指定的私下管道取得金鑰檔，放在 **repo 以外**的資料夾，不要複製進專案、不要貼到文件、聊天或 commit；再把 `GOOGLE_APPLICATION_CREDENTIALS` 設為該檔案路徑，重新啟動後端。

取得金鑰後測試自己的 Guided Notes：

1. 試算表必須是**原生 Google 試算表**；上傳的 .xlsx 要先「另存為 Google 試算表」。
2. 老師登入後在「匯入題目」複製**服務帳戶 email**，到試算表「共用」，加為**編輯者**。
3. 貼上試算表連結（或 ID）按「匯入」。
4. 想測試寫回時，請先複製一份試算表再測，避免覆蓋正式講義。

完整的人工驗證步驟見 [`specs/005-export-and-restart/quickstart.md`](./specs/005-export-and-restart/quickstart.md)；試算表範本在 [`specs/002-guided-notes-import/samples/`](./specs/002-guided-notes-import/samples/)。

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
npm test -- --run
```

前端建置（先做 TypeScript 型別檢查再打包）：

```powershell
cd frontend
npm run build
```

自動測試不需要金鑰、不連網（Google 行為由假的閘道模擬）。

人工驗證步驟在各子功能的 `quickstart.md`，執行紀錄在 `manual-verification.md`，位置見上方「文件」表格。

## 圖表

PlantUML 原始檔與 PNG 在 `diagrams/`（PNG 的寬與高都須小於 4096 px）。`plantuml.jar` 不進 repo；下載後放在專案根目錄，需要 Java 與 Graphviz，重新產生 PNG：

```powershell
java -jar plantuml.jar "./diagrams/*.puml"
```
