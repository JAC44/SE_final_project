# Quickstart & 驗證指南：子功能 1 — 登入、組別加入與活動階段同步

本文件說明如何在本機啟動系統、執行自動測試，以及進行人工驗證（constitution 原則 X）。
介面細節請見 [contracts/http-api.md](./contracts/http-api.md)、[contracts/websocket.md](./contracts/websocket.md)；
資料規則見 [data-model.md](./data-model.md)。

> **示範帳密**：老師帳號 `T001`、密碼 `T001`，**僅供本機示範使用**，不得用於任何實際環境。

## 1. 前置需求

| 工具 | 版本 |
|------|------|
| Python | 3.12 以上（開發機為 3.14） |
| uv | 用於建立後端虛擬環境 |
| Node.js | 20 以上（開發機為 24） |
| 瀏覽器 | 任一現代瀏覽器，可開多個分頁 |

## 2. 啟動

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

開啟 `http://localhost:5173/`（學生加入）與 `http://localhost:5173/teacher`（老師登入）。

### 示範「開啟搶答成功」（子功能 2 完成前）

子功能 2 完成前題目數固定為 0。要驗證開啟成功的情境，以示範題目數啟動後端：

```powershell
$env:VIBE_DEV_QUESTION_COUNT = "3"; uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

> **已由子功能 2 取代：請先匯入題目。** `VIBE_DEV_QUESTION_COUNT` 已移除，上面的指令不再有效；
> 請照 [子功能 2 quickstart](../002-guided-notes-import/quickstart.md) 匯入題目後，再驗證「開啟搶答」。

## 3. 自動測試

```powershell
cd backend; uv run pytest
```

```powershell
cd frontend; npm test
```

預期：全部通過。

## 4. 人工驗證步驟

每一步記錄「通過／失敗」與備註。建議由不熟悉系統的同學執行（SC-008：10 分鐘內完成）。

### A. 登入與加入（後端以預設方式啟動，題目數 0）

| # | 操作 | 預期結果 | 對應 |
|---|------|----------|------|
| A1 | 分頁 T1 開 `/teacher`，輸入 `T001` / `wrong` | 顯示「帳號或密碼錯誤」，留在登入畫面 | FR-003 |
| A2 | T1 帳密留空送出 | 同上 | FR-003 |
| A3 | T1 輸入 `T001` / `T001` | 進入控制台，階段「準備中」，Group1–Group10 人數皆 0 | FR-002、FR-006 |
| A4 | 分頁 S1 開 `/`，輸入 `Group1` | 進入學生畫面，顯示 Group1、準備中；T1 的 Group1 變 1 | FR-005、FR-021 |
| A5 | 分頁 S2 輸入 ` group1 `（小寫、含空白） | 加入成功，顯示 `Group1`；T1 的 Group1 變 2 | FR-007、FR-008 |
| A6 | 分頁 S3 輸入 `Group2` | 加入成功；T1 的 Group2 變 1 | |
| A7 | 分頁 S4 輸入 `Group99` | 顯示「組別代碼不存在」，留在加入畫面 | FR-009 |
| A8 | S4 不輸入直接送出 | 顯示「請輸入組別代碼」 | FR-010 |
| A9 | 檢查 S1–S3 畫面 | 只看到自己的組別與階段，看不到他組或人數 | FR-011 |
| A10 | 重新整理 S3 | S3 回到加入畫面；T1 的 Group2 變 0 | FR-004、R3 |
| A11 | 開新分頁 T2 開 `/teacher` | 顯示登入畫面（不沿用 T1 身分） | FR-004 |
| A12 | 瀏覽器開發者工具檢查 Cookie 與 Local/Session Storage | 皆無本系統資料 | FR-004 |

### B. 開啟搶答被拒（題目數 0）

| # | 操作 | 預期結果 | 對應 |
|---|------|----------|------|
| B1 | T1 按「開啟搶答」 | 顯示「尚未匯入題目，無法開啟搶答」，階段維持準備中；學生畫面不變 | FR-015、SC-005 |

### C. 組別管理（準備中）

| # | 操作 | 預期結果 | 對應 |
|---|------|----------|------|
| C1 | T1 新增 `TeamA` | 清單出現 TeamA；新分頁以 `teama` 可加入 | FR-022 |
| C2 | T1 新增 `group3` | 顯示「組別代碼已存在」 | FR-022 |
| C3 | T1 將 Group1（S1、S2 在線）改名為 `TeamC` | 2 秒內 S1、S2 回到加入畫面，顯示「組別代碼已變更為 TeamC，請以新代碼重新加入」；其他組別的分頁（例如 C1 以 TeamA 加入的分頁）不受影響；T1 清單出現 TeamC（0 人） | FR-024、SC-009 |
| C4 | S1 輸入 `Group1`；再輸入 `TeamC` | 先顯示「組別代碼不存在」；改輸入後加入成功，T1 的 TeamC 變 1 | FR-024 |
| C5 | T1 移除 TeamC（S1 在線） | 2 秒內 S1 回到加入畫面並顯示「該組別已被移除」；T1 清單不再有 TeamC | FR-024、SC-009 |
| C6 | S1 被踢回後，以瀏覽器主控台用舊 token 呼叫 `GET /api/activity/phase` | 回應 401 `UNAUTHENTICATED` | FR-024 |
| C7 | T1 將 Group10（無成員）改名為 `TeamB` | 成功；`Group10` 無法再加入，`TeamB` 可加入 | FR-022 |

### D. 階段切換與同步（以 `VIBE_DEV_QUESTION_COUNT=3` 重啟後端；已由子功能 2 取代：請先匯入題目）

重啟後所有分頁回到登入／加入畫面（R3、4401）。重新準備：T1、T2 以老師登入；S1、S2 加入 Group1；S3 加入 Group2。

| # | 操作 | 預期結果 | 對應 |
|---|------|----------|------|
| D1 | T1 按「開啟搶答」 | 2 秒內 T1、T2、S1–S3 皆顯示「搶答中」，皆不需重新整理；T1、T2 僅「結束搶答」可按 | FR-016、FR-019、FR-004a |
| D2 | T1 修改組別清單 | 被拒，顯示「只有在『準備中』才能修改組別代碼」 | FR-023 |
| D3 | 新分頁 S5 加入 Group3 | 加入後立即顯示「搶答中」 | FR-005、FR-017 |
| D4 | T2 按「結束搶答」 | 2 秒內所有分頁顯示「已結束」；兩個老師分頁的按鈕皆不可按 | FR-016、FR-019 |
| D5 | 新分頁 S6 加入 Group4 | 加入成功並顯示「已結束」 | FR-005 |

### E. 並發與異常

| # | 操作 | 預期結果 | 對應 |
|---|------|----------|------|
| E1 | 重啟後端（題目數 3），T1、T2 登入；兩分頁幾乎同時按「開啟搶答」 | 只有一次轉換；另一分頁顯示目前階段為「搶答中」的提示 | FR-018 |
| E2 | 停止後端約 3 秒後重新啟動 | 所有分頁回到登入／加入畫面（伺服器已不認得 token） | 時序圖第 5 段 |
| E3 | 以學生 token 直接呼叫 `POST /api/activity/phase/open-answering`（例如瀏覽器主控台 `fetch`） | 回應 403 `FORBIDDEN`，階段不變 | FR-014、SC-007 |

## 5. 效能抽測（SC-003）

開 1 個老師分頁與 30 個學生分頁（可用 `backend/tests/ws` 中的多連線測試代替手動開分頁），
切換階段後所有分頁在 2 秒內更新。

## 6. 程式碼與圖表一致性檢查（constitution 原則 VIII）

實作完成後逐項確認，任何不一致須修正程式或更新圖表並重新產生 PNG：

- [ ] `sf1-class.puml` 中每個類別都有對應的後端類別或模組，方法名稱一致（Python 以 snake_case 對應）。
- [ ] `ActivityPhase` 四個值與轉換規則與類別圖註解一致。
- [ ] `sf1-sequence.puml` 六段流程（登入、加入、開啟、結束、斷線與離開、組別移除／改名踢回）的呼叫順序與實作一致。
- [ ] `system-component.puml` 中子功能 1 的組件都存在，且相依方向一致（例如 `ActivityPhaseManager` → `QuestionCountProvider`）。
- [ ] 前端「階段同步用戶端」為單一模組，老師控制台與學生畫面都透過它訂閱階段。
