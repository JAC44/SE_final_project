# Research: 子功能 3＋4 — 搶答流程與結果確認

本文件記錄 plan 階段的技術決定。每項以「決定／理由／考慮過的其他做法」整理。
既有程式依據：`backend/app/state.py`（`activity_lock` 是唯一的鎖）、`services/phase_manager.py`（在鎖內轉換並廣播）、
`services/broadcaster.py`、`api/ws.py`（連線後送 `snapshot`）、`domain/phase.py`（轉換表已有 `publish_result`）。

---

## R1. 鎖：沿用 `activity_lock`，不另設提交鎖

**決定**：送出答案、結束搶答、改選／標記判定、公布結果，全部在既有的 `AppState.activity_lock` 內執行。不新增提交鎖。

**理由**：
- FR-012 要求「送出」與「結束搶答」不交錯。結束搶答本來就在 `activity_lock` 內，送出若用另一把鎖，仍必須再取得 `activity_lock` 才能確認階段；
  兩把鎖會產生取得順序問題（可能死結），也沒有換到任何並行度。
- 臨界區很短：只有記憶體內的檢查與寫入，加上本機 WebSocket 推送（見 R10），沒有網路 I/O（Google Sheets 讀取不在鎖內，子功能 2 已如此）。
- 示範規模約 10 組、50 個分頁，同一把鎖的排隊時間遠低於 2 秒目標（SC-002、SC-007）。
- 與子功能 1、2 一致：組別管理、匯入取代題庫、階段切換都用同一把鎖，因此「改名中不會開啟搶答」「匯入中不會開啟搶答」等既有保證不變。

**其他做法**：
- 另設 `submission_lock`：送出之間互斥，但仍須與階段切換互斥，最後要同時持有兩把鎖，複雜且易錯。否決。
- 每題一把鎖：可讓不同題的送出並行，但同樣要再取得 `activity_lock` 確認階段，且示範規模不需要。否決。
- 無鎖（依賴 asyncio 單執行緒）：檢查與寫入之間若有 `await`（例如推送）就會被插隊，無法保證「同組只成功一次」。否決。

## R2. 送出是一個不可分割的步驟

**決定**：`SubmissionService.submit()` 在一次 `async with activity_lock:` 內依序完成，中間不 `await` 任何會讓出控制權的操作，直到寫入完成：

1. 檢查階段：不是「搶答中」→ `ANSWERING_NOT_OPEN`（準備中）或 `ANSWERING_CLOSED`（已結束／結果已公布）。
2. 檢查題號存在 → 否則 `QUESTION_NOT_FOUND`。
3. 檢查本組是否已送出此題 → `ALREADY_SUBMITTED`。
4. 檢查作答格數 = 該題作答格數 → 否則 `CELL_COUNT_MISMATCH`。
5. 正規化並驗證每一格（R5、R4）：收集**所有**空白格與過長格，任一不合格 → `INCOMPLETE_ANSWER`（`emptyCells`）或 `ANSWER_TOO_LONG`（`tooLongCells`）；兩者都有時回 `INCOMPLETE_ANSWER` 並同時附上兩個清單。
6. 指派序號與順位（R3）。
7. 建立不可變的 `Submission` 並一次加入 `SubmissionBook`（單一指派，沒有部分寫入）。
8. 推送（R10）。

學生身分檢查（只有學生能送出、身分有效）在 API 層用 `require_student` 完成，不在鎖內。

**理由**：檢查順序讓錯誤訊息可預期：階段錯誤最優先（老師結束搶答後，任何送出都看到「搶答已結束」）；
「本組已送出」排在內容檢查之前，因為同組成員最需要知道的是「已經送過了」，而不是自己的內容哪裡不合格。
驗證在寫入之前全部完成，任何一格不合格就整筆拒絕，`SubmissionBook` 完全不變（不留部分資料）。

**其他做法**：先在鎖外驗證內容再進鎖。可縮短臨界區，但驗證只是字串處理（微秒等級），放在鎖內讓錯誤優先順序固定，較易測試。否決。

## R3. 提交順位

**決定**：
- `SubmissionBook` 持有一個全域、單調遞增的 `next_seq`（從 1 起），每接受一筆就 `+1`，寫入 `Submission.received_seq`。
- 順位 `rank = 該題已接受的提交數 + 1`，同樣在鎖內計算。
- 兩者都只在 R2 的第 6 步、持有鎖時產生；用戶端送來的任何時間或順序欄位一律不讀（請求模型只接受 `questionNumber` 與 `answers`，多餘欄位忽略）。
- `received_at`（伺服器時間）只記錄供除錯，不用於排序。

**理由**：鎖保證各送出依序進入臨界區，因此同一題的 rank 必為 1、2、3…，不重複、不跳號（FR-014、FR-015、SC-003）。
`received_seq` 讓跨題的先後也可重現，供測試與子功能 5 匯出排序使用。不用時間戳排序，避免同一毫秒的平手與時鐘倒退。

**其他做法**：以 `time.monotonic()` 排序。仍有平手問題，且順位不是在寫入時就確定。否決。

## R4. 字數計算：「畫面上看到的一個字」＝擴充字素群

**決定**：
- 後端新增純函式 `count_graphemes(text) -> int`（`backend/app/domain/text_length.py`），以 Python 標準程式庫實作**簡化版 Unicode 擴充字素群（UAX #29）**，**不新增相依套件**。
  規則（依序判斷「目前字元是否接在前一個字素群之後」）：
  1. `\r\n` 算一個；
  2. 組合字元接在前面：`unicodedata.category` 為 `Mn`、`Me`、`Mc` 的字元（含 `U+20E3` 鍵帽組合符號）；
  3. 變體選擇符接在前面：`U+FE00–U+FE0F`、`U+E0100–U+E01EF`；
  4. 膚色修飾符接在前面：`U+1F3FB–U+1F3FF`；
  5. 標籤字元接在前面：`U+E0020–U+E007F`（例如英格蘭旗幟）；
  6. 零寬連接符 `U+200D` 接在前面，且**它後面的下一個字元也接在同一群**（家庭、職業等組合型表情）；
  7. 區域指示符 `U+1F1E6–U+1F1FF` 兩兩成對算一個（國旗）；
  8. 韓文字母 L+V(+T)（`U+1100–U+11FF`、`U+A960–U+A97F`、`U+D7B0–U+D7FF`）連續組合算一個；
  9. 其他字元各自開始新的字素群（中文、全形標點、英數各 1 字）。
- 前端以瀏覽器內建 `Intl.Segmenter(undefined, { granularity: "grapheme" })` 計數，只用於輸入時顯示「n／200」與事先提示；**伺服器的計數才是準則**。
- 兩邊使用同一組測試案例（列在 `contracts/http-api.md` §字數計算），確保結果一致。

**測試案例**（每列都要在 pytest 與 Vitest 中出現，預期值相同）：

| 輸入 | 說明 | 字數 |
|------|------|------|
| `中文，答案。` | 中文與全形標點 | 6 |
| `ABC def` | 半形英數與空白 | 7 |
| `👍` | 單一表情 | 1 |
| `👍🏽` | 表情＋膚色修飾 | 1 |
| `👨‍👩‍👧‍👦` | 家庭（ZWJ 組合，7 個碼位） | 1 |
| `👩🏽‍💻` | 膚色＋ZWJ 職業 | 1 |
| `🇹🇼🇯🇵` | 兩個國旗（4 個區域指示符） | 2 |
| `🇹` | 落單的區域指示符 | 1 |
| `🏴󠁧󠁢󠁥󠁮󠁧󠁿` | 標籤序列旗幟 | 1 |
| `1️⃣` | 鍵帽（數字＋FE0F＋20E3） | 1 |
| `❤️` | 符號＋變體選擇符 | 1 |
| `é`（e＋U+0301） | 組合重音 | 1 |
| `각`（U+1100 U+1161 U+11A8） | 韓文字母組合 | 1 |
| `a\r\nb` | CRLF 算一個 | 3 |
| 200 個 `👨‍👩‍👧‍👦` | 剛好 200 字（1400 個碼位） | 200（可送出） |
| 199 個 `中` ＋ 1 個 `👍🏽` | 剛好 200 字 | 200（可送出） |
| 201 個 `中` | 超過 | 201（拒絕） |
| 200 個 `中` ＋ 前後空白 | 去除空白後 200 | 200（可送出） |

已用 Node 24 的 `Intl.Segmenter` 確認上表的表情、國旗、鍵帽、組合重音、韓文案例都計為 1。

**理由**：使用者以「看到幾個字」理解上限（clarify Q4）。以碼位計會讓一個家庭表情算 7 字，以 UTF-16 計還會更多，都與畫面不符。
Python 3.14 的 `unicodedata`（Unicode 16.0）沒有字素群切分功能，完整 UAX #29 需要 `Grapheme_Cluster_Break` 與 `Extended_Pictographic` 屬性表；
上述簡化規則以標準程式庫的 `category` 加少量碼位範圍，涵蓋課堂答案會出現的所有情況，約 50 行程式即可完成並逐條測試。

**其他做法**：
- `regex` 套件的 `\X`，或 `grapheme` 套件：結果最完整，但新增相依套件（使用者要求盡量不新增）。保留為退路：若人工驗證發現落差，再評估引入 `regex`。
- 以碼位（`len(str)`）計：表情符號會被算成多個字，違反 clarify 決定。否決。
- 只靠前端計數：違反「伺服器為準則」，且可被繞過。否決。

**已知差異**：少數罕見序列（例如印度文字的連字規則 `InCB`）簡化版可能比瀏覽器多算；這類輸入在本課堂情境極少出現，且多算只會讓上限更嚴格，不會讓過長答案通過。

## R5. 答案正規化

**決定**：每格答案先把 `\r\n`、`\r` 換成 `\n`，再以 Python `str.strip()` 去除前後空白（含全形空白 `U+3000`、換行、Tab），保存去除後的結果；
中間的空白與換行保留。去除後為空 → 空白格。不做 NFKC（全形標點、全形英數照原樣保存與顯示，與子功能 2 補充的敘述一致）。

**理由**：符合 spec Edge Cases「答案前後空白」。`str.strip()` 與 JavaScript `String.prototype.trim()` 都會去除 `U+3000`，前後端判斷一致。

## R6. 資訊隔離：集中的投影函式

**決定**：新增 `backend/app/services/view_projector.py`，提供唯一的投影函式：

```text
ViewProjector.project(session) -> dict   # 依「角色 × 階段」產生該連線可以看到的全部資料
```

- 所有給前端的題目、提交、判定、結果資料**只能**經由這個函式產生：
  1. HTTP：`GET /api/view` 回傳 `ViewProjector.project(session)`；`POST /api/answers` 成功時回傳送出者的新 view（不另外組資料）。
  2. WebSocket：連線認證後的 `snapshot` 內含 `view`；之後每次狀態變更推送 `view_updated`，內容同樣由 `ViewProjector.project` 產生。
  3. 重新連線：前端重連時重新送 `auth`，伺服器回新的 `snapshot`（含 `view`），與第 1 次連線同一路徑。
- 投影規則（完整欄位見 `contracts/view-projection.md`）：

| 角色＼階段 | 準備中 | 搶答中 | 已結束 | 結果已公布 |
|-----------|--------|--------|--------|------------|
| 學生 | 組別、階段 | 題目（題號、作答格數、各格敘述與已截斷）＋**本組**各題送出狀態與答案 | 組別、階段、`"awaitingConfirmation": true`（畫面顯示「老師確認中」） | 公布結果：每題敘述、判定、各組答案與順位 |
| 老師 | 組別、階段（題庫摘要沿用子功能 2） | 作答狀況：每題 × 每組送出狀態、答案、順位 | 作答狀況＋每題判定 | 公布結果（與學生相同內容）＋作答狀況 |

- 投影函式採「白名單」組裝：逐欄位建立新的 dict，不把領域物件整個序列化，因此新增欄位不會意外外洩。
- 學生投影永遠不含：其他組的任何提交資訊、任何 `rank`／`receivedSeq`（含本組，直到公布）、送出者 sessionId、作答格的工作表或儲存格位置、試算表 ID。

**理由**：constitution 原則 II 要求伺服器端強制隔離。三個通道共用一個函式，只要對這個函式做「角色 × 階段」的完整測試，
就能覆蓋所有通道；各通道另有少量整合測試確認確實呼叫了它（R14）。

**其他做法**：每個通道各自組資料。容易漏改其中一個通道而外洩。否決。

## R7. 推送對象：只通知受影響的連線

**決定**：

| 事件 | 推送對象 | 內容 |
|------|----------|------|
| 階段變更（開啟、結束、公布） | 所有已連線的老師與學生 | 先送既有的 `phase_changed`，再送各自的 `view_updated` |
| 送出被接受 | **只有**送出組的成員 ＋ 所有老師 | 各自的 `view_updated` |
| 判定變更 | **只有**老師 | 各自的 `view_updated` |
| 送出被拒絕 | 不推送（只有 HTTP 錯誤回應給送出者） | — |

**理由**：若送出後對所有學生推送（即使內容不變），學生就能從「收到通知的時間」推測他組剛送出，屬於作答狀況外洩（FR-017、SC-005）。
只推送給受影響的連線，其他組在搶答中收到的訊息數量與他組行為無關。

## R8. 判定：每題一筆、依收到順序套用

**決定**：
- `ResultDecisionBook` 每題一筆 `ResultDecision(question_number, kind, winner_group, is_default)`；題組也只有一筆（clarify Q1）。
- 結束搶答時（在同一次轉換、同一把鎖內）呼叫 `init_defaults()`：有提交 → `WINNER`＝rank 1 的組；沒有提交 → `NO_CORRECT`；`is_default=True`。
- `POST /api/results/decisions` 在鎖內：確認階段為「已結束」→ 題號存在 → `WINNER` 時組別必須是該題有送出的組別 → 寫入（`is_default=False`）。
  與目前判定相同 → 不變更、不推送，回 200 與目前判定。
- 多個老師分頁的變更依取得鎖的先後套用，後到者生效，**不**比對畫面上的「原判定」（clarify Q3）。
- 公布：`publish_result` 轉換在鎖內進行，公布結果直接讀 `ResultDecisionBook` 當下內容；轉換完成後階段為「結果已公布」，之後的判定變更在第 1 步就被拒絕（FR-029）。

**理由**：判定變更與公布共用同一把鎖，因此「公布前已套用的改選一定被納入、公布後的改選一定被拒絕」（spec Edge Cases）。

## R9. 階段機：沿用 `ActivityPhaseManager`，保持單向

**決定**：
- 轉換表 `TRANSITIONS` 已有 `publish_result: ENDED → RESULT_PUBLISHED`，不修改；「結果已公布」仍無出邊。**[由 005 修訂](../005-export-and-restart/data-model.md)（D5）**：「結果已公布」新增到「準備中」的重新開始出邊，階段機不再保持單向。
- `ActivityPhaseManager._transition()` 新增「轉換後掛鉤」：在鎖內、廣播前呼叫 `state.answering.on_phase_entered(target)`：
  - 進入 `ENDED` → `ResultDecisionBook.init_defaults()`；
  - 進入 `RESULT_PUBLISHED` → 標記判定已鎖定（之後 `set()` 一律拒絕，作為第二道保護）。
- 新增 `POST /api/activity/phase/publish-result`（老師），呼叫 `ResultConfirmationService.publish()` → `phase_manager.publish_result()`；回應格式沿用 `PhaseChangeResponse`。
- 錯誤沿用子功能 1 的 `INVALID_TRANSITION`（「目前階段為「{階段}」，無法執行此操作」），兩個老師分頁同時公布時，第二個收到此錯誤（FR-028）。

## R10. 推送在鎖內完成

**決定**：與子功能 1 的 `ActivityPhaseManager` 相同，寫入後、釋放鎖前完成推送（`asyncio.gather` 並行送出，單一連線失敗只標記斷線）。

**理由**：推送在鎖內，老師分頁收到的作答狀況順序與順位順序一致，不會出現「先收到 rank 2、再收到 rank 1 的舊畫面」。
本機 50 個連線的推送遠低於 100 毫秒，對臨界區長度影響小。每則 `view_updated` 都是完整的 view（不是增量），前端直接取代，不需合併。

**其他做法**：鎖外推送並加版本號讓前端丟棄舊版。較複雜，示範規模不需要。否決。

## R11. HTTP 與錯誤代碼

**決定**（完整見 `contracts/http-api.md`）：

| 端點 | 身分 | 說明 |
|------|------|------|
| `GET /api/view` | 任何有效身分 | 回傳 `ViewProjector.project(session)` |
| `POST /api/answers` | 學生 | 本體 `{ "questionNumber": "1", "answers": ["…", "…"] }`；成功回 `{ "accepted": true, "view": … }` |
| `POST /api/results/decisions` | 老師 | 本體 `{ "questionNumber": "1", "kind": "WINNER", "winnerGroup": "Group1" }` 或 `kind: "NO_CORRECT"` |
| `POST /api/activity/phase/publish-result` | 老師 | 已結束 → 結果已公布 |

新增錯誤代碼：`STUDENT_ONLY`（403）、`ANSWERING_NOT_OPEN`（409）、`ANSWERING_CLOSED`（409）、`ALREADY_SUBMITTED`（409）、
`QUESTION_NOT_FOUND`（404）、`CELL_COUNT_MISMATCH`（422）、`INCOMPLETE_ANSWER`（422）、`ANSWER_TOO_LONG`（422）、
`DECISION_LOCKED`（409，非「已結束」時改選）、`GROUP_NOT_SUBMITTED`（422）。沿用 `INVALID_TRANSITION`、`FORBIDDEN`、`UNAUTHENTICATED`。

題號放在本體而非路徑：題號可能是「第1題」這類含中文的寫法，放在 JSON 本體可避免網址編碼問題。

## R12. 前端

**決定**：
- `SessionProvider` 新增 `view` 狀態；`PhaseSyncClient` 處理 `snapshot.view` 與 `view_updated`，直接取代 `view`。
- 新增元件（皆以 React 文字節點顯示，沿用子功能 2 補充的 `white-space: pre-wrap`，不使用 `dangerouslySetInnerHTML`，不解析 Markdown）：
  - 共用 `PlainText`（純文字、保留換行）、`QuestionCellDescription`（空敘述顯示「（無題目敘述）」、已截斷標示）、`PublishedResults`（學生與老師共用）。
  - 學生：`AnsweringView`（題目清單、每題作答表單、「本組已送出」）、`AwaitingConfirmation`（「老師確認中」）。
  - 老師：`AnswerBoard`（每題 × 每組）、`ResultConfirmationPanel`（判定選擇、確認對話框、「公布結果」）。
- 字數提示：`graphemeLength(text)` 使用 `Intl.Segmenter`；超過 200 時在該格顯示提示並停用送出按鈕，但最終以伺服器回應為準（伺服器回 `ANSWER_TOO_LONG` 時標出對應格）。
- 未送出的草稿只存在元件狀態（React state），不寫入 localStorage／sessionStorage／Cookie；`noBrowserStorage.test.tsx` 持續有效。
- 確認提示沿用子功能 1 `GroupPanel` 的 `role="dialog"` 對話框做法（不用 `window.confirm`），便於測試。

## R13. 子功能 5 的交接

**決定**：`ResultConfirmationService.confirmed_results()` 只在「結果已公布」回傳 `list[ConfirmedResult]`：每題題號、判定、勝出組在各作答格的答案（`NO_CORRECT` 時為 `None`）。
子功能 5 再以 `QuestionBank.answer_cells_of()` 取得作答格位置寫回。本功能不提供匯出端點。

## R14. 測試策略

**決定**：
- **後端 pytest**（`FakeSheetsGateway` 或直接以 `QuestionBank.replace()` 放入題庫，不連網）：
  - `tests/unit/test_text_length.py`：R4 的全部案例（參數化）。
  - `tests/unit/test_submission_service.py`：驗證順序、整題拒絕不留資料、不可變、序號與順位。
  - `tests/unit/test_submission_concurrency.py`：
    - 10 組以 `asyncio.gather` 同時送出同一題，重複 100 次：rank 恰為 1..10、`received_seq` 嚴格遞增、無重複（SC-003）；
    - 同組 5 個成員同時送出同一題，重複 100 次：恰 1 筆被接受、其餘 `ALREADY_SUBMITTED`、保存的答案等於被接受者的答案（SC-004）；
    - 送出與結束搶答同時：結束前接受的保有順位，結束後的全部 `ANSWERING_CLOSED`。
  - `tests/unit/test_result_decisions.py`：預設判定、改選限制、後到者生效、公布後鎖定、公布與改選同時。
  - `tests/unit/test_view_projector.py`：**角色 × 階段 × 情境**的參數化矩陣。每個情境放入帶有特殊標記的答案（例如 `SECRET-Group2-Q1`），
    把學生投影序列化為 JSON 後斷言不含其他組的標記、不含 `rank`／`receivedSeq`／`submittedBy`／`cell`／`sheetName` 等鍵。
  - `tests/api/test_answers_api.py`、`tests/api/test_results_api.py`：HTTP 狀態、錯誤代碼、身分檢查。
  - **隔離通道測試**（每個階段 × 每種通道）：
    - `tests/api/test_view_isolation_http.py`：`GET /api/view` 與 `POST /api/answers` 回應；
    - `tests/ws/test_view_isolation_ws.py`：送出、判定變更、階段變更時各連線收到的推送（含「他組送出時，本組收不到任何訊息」）；
    - `tests/ws/test_view_isolation_reconnect.py`：斷線後重新 `auth` 的 `snapshot`，以及搶答中新加入成員的第一個 `snapshot`。
  - 回歸：子功能 1、2、2 補充的既有測試全部通過（以 `regression-baseline.md` 記錄實作前後數量）。
- **前端 Vitest**：`graphemeLength` 與後端相同的案例；學生作答表單（整題送出、空白提示、字數提示、本組已送出）；
  老師作答狀況與確認對話框；公布結果；純文字顯示（`<script>`、`<b>`、Markdown、網址原樣）；`view_updated` 取代畫面。
- **人工驗證**：`quickstart.md` §3 只留模板（不代填），另由 tasks 建立「由人執行」的任務。

## R15. 相依套件

**決定**：前後端都不新增相依套件。後端字素群以標準程式庫實作（R4）；前端使用瀏覽器內建 `Intl.Segmenter`。
