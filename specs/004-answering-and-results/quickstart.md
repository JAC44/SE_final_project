# Quickstart: 子功能 3＋4 — 搶答流程與結果確認

## 1. 前置條件

- 已完成子功能 1、2、2 補充的環境設定（Python 3.14 ＋ uv、Node 24）。
- 人工驗證需要能匯入的 Guided Notes：可用 `specs/002-guided-notes-import/samples/` 的題組版範本，另存為 Google 試算表並分享給服務帳戶（同子功能 2 quickstart）。
- 服務帳戶金鑰路徑以環境變數 `GOOGLE_APPLICATION_CREDENTIALS` 指定；金鑰不得放進 repo、文件或截圖。
- 老師示範帳密 `T001`／`T001`（**僅供本機示範使用**）。

## 2. 自動測試

```powershell
cd backend; uv run pytest
```

```powershell
cd frontend; npm test
```

```powershell
cd frontend; npm run build
```

預期：全部通過；子功能 1、2、2 補充既有測試數量不減少（實作時記錄於 `regression-baseline.md`）。
重點測試檔與涵蓋內容見 [research.md](./research.md) R14；隔離規則見 [contracts/view-projection.md](./contracts/view-projection.md)。

## 3. 人工驗證模板（由人填寫，AI 不代填）

**準備**：匯入題組版範本（4 題、6 個作答格；題 1 有 2 格，題 4 不送出），開 2 個老師分頁（T1、T2）與 4 個學生分頁：
Group1 甲、Group1 乙、Group2、Group3。

**執行紀錄**（SC-010：由一位不熟悉系統的同學在 15 分鐘內完成並全部符合預期）

| 項目 | 紀錄 |
|------|------|
| 執行者（姓名或代號） | |
| 執行者是否熟悉本系統（是／否） | |
| 開始時間 | |
| 結束時間 | |
| 總耗時（分鐘；須在 15 分鐘內） | |

| 步驟 | 操作 | 預期結果 | 實際結果 | 計時（秒） | 通過 | 執行者／日期 |
|------|------|----------|----------|------------|------|--------------|
| H1 | 準備中，各學生分頁加入組別 | 學生只看到組別與「準備中」，沒有題目 | | | | |
| H2 | T1 開啟搶答 | 所有學生 2 秒內看到 4 題；題 1 有 2 格，敘述分別為 C5、C6 的內容；空敘述顯示「（無題目敘述）」 | | 學生看到題目： | | |
| H3 | 新開分頁以 Group1 加入（搶答中） | 立即看到題目 | | | | |
| H4 | Group1 甲只填題 1 第 1 格就送出 | 拒絕並指出第 2 格未填寫；本組仍未送出 | | | | |
| H5 | Group1 甲在第 1 格貼入 201 個中文字 | 輸入時提示超過 200 字；送出被拒並指出第 1 格 | | | | |
| H6 | Group1 甲填入含 `👨‍👩‍👧‍👦` 與 `<b>粗</b>` 的答案並送出題 1 | 成功；Group1 乙 2 秒內看到「本組已送出」與原樣文字答案 | | 乙看到已送出： | | |
| H7 | Group1 乙再送出題 1 | 「本組已送出此題，不可修改」，答案不變 | | | | |
| H8 | Group2、Group3 依序送出題 1 | T1、T2 2 秒內顯示題 1：Group1 順位 1、Group2 順位 2、Group3 順位 3 | | 老師看到更新： | | |
| H9 | 搶答中檢視 Group2、Group3 學生畫面 | 只看到本組狀態與答案；看不到他組是否送出、答案或任何順位 | | | | |
| H10 | T1 結束搶答 | 所有學生只看到「老師確認中」（連本組答案也不顯示）；T1、T2 看到題 1 預設 Group1、題 4 預設「無人答對」 | | | | |
| H11 | 已結束時重新整理 Group2 分頁並重新加入 | 仍只看到「老師確認中」 | | | | |
| H12 | T1 把題 1 改為 Group2（確認提示中按確認） | T1、T2 2 秒內都顯示題 1＝Group2；學生畫面不變 | | | | |
| H13 | T1、T2 幾乎同時分別把題 1 改為 Group3 與 Group1 | 兩個分頁最後顯示相同判定（後送到者） | | | | |
| H14 | T1 按「公布結果」並確認 | 所有分頁 2 秒內看到每題敘述、勝出組或「無人答對」、各組答案與順位（純文字） | | 學生看到結果： | | |
| H15 | T2 嘗試改選題 1 | 被拒絕，判定不變 | | | | |
| H16 | 結果已公布時新開學生分頁加入 | 看到相同的公布結果 | | | | |

**機敏資料檢查**：驗證過程的截圖或紀錄不得包含金鑰內容或金鑰檔路徑以外的憑證資訊。

## 4. 圖表一致性檢查（實作完成後）

逐項比對 `diagrams/sf34-class.puml`、`sf34-submit-sequence.puml`、`sf34-result-sequence.puml`、`system-component.puml` 與程式碼：

- [ ] 類別與方法名稱（`SubmissionService.submit`、`RankingService.assign`、`SubmissionBook`、`ResultDecisionBook`、`ResultConfirmationService`、`ViewProjector.project`、`AnswerBroadcaster`）與程式一致
- [ ] 送出的檢查順序與時序圖（一）相同，且全部在 `activity_lock` 內
- [ ] 錯誤代碼列舉與 `contracts/http-api.md` 相同
- [ ] 結束搶答時建立預設判定、公布時鎖定判定，與時序圖（二）相同
- [ ] 推送對象與 `contracts/view-projection.md` 的推送表相同
- [ ] 若有差異：改程式或改圖，並重新產生 PNG
