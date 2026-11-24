# 圖表與程式碼一致性檢查（constitution 原則 VIII）— 子功能 3＋4

**日期**：2026-11-24｜**範圍**：`diagrams/sf34-class.puml`、`sf34-submit-sequence.puml`、`sf34-result-sequence.puml`、`system-component.puml`
**方法**：依 [quickstart.md](./quickstart.md) §4 逐項比對圖與 `backend/app/`、`frontend/src/`。不一致時以實作符合 spec 為準更新 `.puml`，
並以 `java -jar plantuml.jar "./diagrams/*.puml"` 重新產生 PNG（無語法錯誤）。**沒有修改任何程式。**

## 結果摘要

- quickstart §4 的 5 個比對項目在結構與行為上**都一致**。
- 比對時發現 **9 項細節差異**（C1–C9），全部更新圖表。
- 另外在階段 3 開始前依你的指示，把 contracts 兩處與實作不一致的地方補明（見最後一節）。

## quickstart §4 比對表

| 檢查項目 | 程式位置 | 一致 |
|----------|----------|------|
| 類別與方法名稱：`SubmissionService.submit`、`RankingService.assign`、`SubmissionBook`、`ResultDecisionBook`、`ResultConfirmationService`、`ViewProjector.project`、`AnswerBroadcaster` | `services/submission_service.py`、`submission_book.py`、`result_confirmation.py`、`view_projector.py`、`broadcaster.py` | 是（細節差異見 C1–C5、C7） |
| 送出的檢查順序與時序圖（一）相同，且全部在 `activity_lock` 內 | `SubmissionService.submit`：階段 → 題號 → 本組已送出 → 格數 → 每格驗證（收集全部不合格格）→ `assign` → `add` → 推送，同一個 `async with activity_lock`，步驟 1–7 之間沒有 `await` | 是 |
| 錯誤代碼列舉與 `contracts/http-api.md` 相同 | `errors.py` 的 `ERROR_TABLE`（10 個新代碼，訊息原文）；`api/routers/answers.py` 的 `to_app_error` 轉出 `phase`、`expected`、`emptyCells`、`tooLongCells`；測試逐列比對 | 是（`DECISION_LOCKED` 的 `phase` 見 C7） |
| 結束搶答建立預設判定、公布時鎖定判定，與時序圖（二）相同 | `ActivityPhaseManager._after_transition`：鎖內、轉換之後、`phase_changed` 之前；`ResultConfirmationService.publish` 只呼叫 `publish_result` | 是 |
| 推送對象與 `contracts/view-projection.md` 的推送表相同 | `AnswerBroadcaster`：階段變更 → `all_sessions()`；送出 → `group_members_and_teachers()`；判定變更 → `teachers()`；被拒絕或判定未變更 → 不推送（`tests/ws/test_submission_push.py`、`test_result_push.py`） | 是 |

## 差異與處理

| # | 差異 | 處理 | 圖 |
|---|------|------|----|
| C1 | `ViewProjector` 的私有方法與圖上不同：實作有 `_own_submissions`、`_board`、`_decisions`、`_results`、`_submission_views`、`_bank_questions`、`_questions`，`questionView` 是模組函式 | 圖上補列這些方法，`questionView` 改註明為模組函式 | `sf34-class` |
| C2 | `AppState` 上還有 `submission_service`、`result_service`、`view_projector`、`answer_broadcaster` | 補列 4 個屬性 | `sf34-class` |
| C3 | `SubmissionBook` 有圖上沒有的 `all()`、`ranking` 屬性與建構參數 `question_order`（讓 `submissions_of_group` 依題目順序排列） | 補列 | `sf34-class` |
| C4 | `SubmitRejection` 還有 `phase`（階段錯誤時）與 `expected`（`CELL_COUNT_MISMATCH`） | 補列 | `sf34-class` |
| C5 | `ActivityPhaseManager` 有私有方法 `_after_transition(target)` 承載轉換後掛鉤 | 補列 `afterTransition` | `sf34-class` |
| C6 | 老師 view 的 `groups` 來自 `GroupRegistry`，元件圖上 `ViewProjector` 沒有連到組別 | 元件圖補 `SView ..> Groups` | `system-component` |
| C7 | `DECISION_LOCKED` 的回應多了 `phase` 欄位（tasks T030 要求、實作與測試都有），圖與契約都沒提 | 圖註明「回應附 phase」；契約同步補明（見下） | `sf34-class` |
| C8 | 時序圖（二）把「題號存在？」畫成 `ResultDecisionBook.get`，實作是檢查題庫（`QuestionBank.current()`） | 改為 `Confirm -> Confirm : 題號存在於題庫？` | `sf34-result-sequence` |
| C9 | 元件圖：公布結果的 `pushViews(全部)` 是由階段機的 `_transition` 送出，不是 `ResultConfirmationService`；階段機掛鉤同時負責「公布鎖定」；SF34 註解仍寫「規格階段」 | `Phase --> ABC` 改為每次階段變更；`Judge --> ABC` 只留判定變更；`Phase ..> Decisions` 補「公布鎖定」；註解改為已實作 | `system-component` |

## 其餘核對一致的項目

- 類別圖：`Answer`／`Submission`／`ResultDecision`／`ConfirmedResult` 的欄位與不可變性、`RankingService.assign`（鎖內呼叫、`nextSeq` 從 1 起）、
  `SubmitErrorCode` 的 8 個代碼、`DecisionKind`、`TextLength.countGraphemes` 的規則說明、`ResultDecisionBook` 的 `locked` 與 `lock()`、
  `ConfirmedResult.winnerAnswers`、所有關聯（含 `ActivityPhaseManager ..> ResultDecisionBook`、`AnswerBroadcaster --> ViewProjector`）。
- 時序圖（一）：開啟搶答（先 `phase_changed`、再 `pushViews(全部)`）、搶答中加入的 `snapshot.view`、送出的八個步驟與各錯誤、同時送出與結束搶答的鎖。
- 時序圖（二）：結束搶答的掛鉤順序、改選的檢查順序（階段 → 題號 → 未送出的組 → 與目前相同不推送 → 寫入並只推送老師）、
  公布（`INVALID_TRANSITION`、只轉換一次、鎖定）、重新整理依階段還原。
- 元件圖：HTTP 與即時通道經由 `ViewProjector`、`SubmissionService → RankingService`、`Judge ..> Submissions`。

## PNG 裁切修正（sf1、sf2 時序圖）

階段 3 完成後另外處理：`sf1-sequence.png`（2627×4096）與 `sf2-sequence.png`（3312×4096）的高度正好是 PlantUML 的 4096 px 上限，
裁出底部檢視後確認**確實被裁切**——sf1 停在「移除或改名」的 `alt` 區塊中間，sf2 停在最後一個說明框的中間，下方的結尾段落與參與者標頭都不見了。

| 圖 | 修正 | 修正前 | 修正後 |
|----|------|--------|--------|
| `sf1-sequence.puml` | 在 `skinparam` 之後加 `scale max 4000 height`（附註解） | 2627×4096（底部被裁切） | **2165×3999** |
| `sf2-sequence.puml` | 同上 | 3312×4096（底部被裁切） | **2745×4000** |

兩張圖修正後寬高都小於 4096 px；再次裁出底部檢視：sf1 的結尾「以新代碼 TeamC 重新加入」與底部的參與者標頭（老師、老師前端、學生、…、PhaseBroadcaster）完整，
sf2 的第 5 段「開啟搶答使用實際題數」與底部的參與者標頭（…、Google Drive API v3）完整，文字都正常顯示、沒有缺字方框。圖的內容沒有改變，只是縮放。
其餘 6 張 PNG 重新產生後尺寸與內容不變（寬高皆小於 4096 px）。

## contracts 的補明（階段 3 開始前）

- `contracts/view-projection.md`：「結果已公布」的老師 view 欄位明確列為 `role`、`phase`、`groups`、`board`、`results`，**不含 `decisions`**。
- `contracts/http-api.md`：`DECISION_LOCKED` 的錯誤回應補上額外欄位 `phase`。
- 已確認 `data-model.md`、`view-projection.md` 其他段落與 `diagrams/sf34-class.puml`（本來就寫「結果已公布 → groups ＋ board ＋ results」）沒有同處矛盾；
  `data-model.md` 沒有描述老師 view 或錯誤欄位。

## 重新產生 PNG

```powershell
java -jar plantuml.jar "./diagrams/*.puml"
```

`sf2-class.png`（T056，加 `scale max 4000 width`，寬度由 4096 降為 4000 並完整顯示右側）、`sf34-class.png`、`sf34-result-sequence.png`、
`system-component.png` 有更新；`sf1-sequence.png`、`sf2-sequence.png` 見上一節；其餘 PNG 內容不變。
