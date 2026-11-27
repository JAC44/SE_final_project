# Tasks: 子功能 5 — 結果匯出與重新開始

**Input**: `specs/005-export-and-restart/` 的 plan.md、spec.md、research.md、data-model.md、contracts/、quickstart.md，以及 `diagrams/sf5-*.puml`、`system-component.puml`、`sf1-class.puml`

**Tests**: 採 TDD：每個 User Story 先寫測試並確認紅燈，再實作。

**Organization**: 依 User Story 分組（US1 匯出 CSV、US2 寫回、US3 重新開始、US4 不同格式範本），實作分成三個可獨立停下來檢查的階段：

| 階段 | 內容 | 任務 | 停止點 |
|------|------|------|--------|
| 階段 1 | 基礎、重新開始（US3）與階段轉換（含既有測試 T1、T2 修訂） | T001–T014 | ✋ 檢查點 1 |
| 階段 2 | CSV 匯出（US1）與寫回（US2）、不同格式範本（US4）——後端 | T015–T031 | ✋ 檢查點 2 |
| 階段 3 | 前端、既有規定標註、回歸檢查（git diff 確認既有測試修訂範圍）、人工驗證模板、圖表一致性 | T032–T048 | ✋ 檢查點 3（PR 前） |

共 48 個任務。

> **說明**：使用者要求「既有測試修訂」放在階段 3。但 T1、T2 斷言的是轉換表本身，階段 1 新增重新開始轉換後這兩個測試必定失敗，
> 若延到階段 3 修訂，檢查點 1 無法全綠。因此**修訂動作**放在階段 1（T007，與轉換表同時），階段 3 的 T044 負責**回歸檢查**：
> 以 `git diff` 確認被修改的既有測試只有 T1、T2，且斷言仍為完全相等或更嚴格。

## Format: `[ID] [P?] [Story] Description`

- **[P]**：可平行（不同檔案、不依賴未完成任務）
- **[Story]**：US1–US4（對應 spec.md）

## 既有測試的修訂清單（只有這 2 處；research R11）

子功能 1～4 的其他測試**一行不改**且必須全部通過；不可為了通過而放寬既有斷言。修訂處各加註解 `# 由 005 修訂：<原因>`。

| # | 檔案與測試 | 原斷言 | 修訂後 | 任務 |
|---|------------|--------|--------|------|
| T1 | `backend/tests/unit/test_phase.py::test_only_three_transitions` | `set(TRANSITIONS) == {3 個動作}`，轉換對恰為 3 組 | 改名 `test_transition_table`：`set(TRANSITIONS) == {"open_answering", "end_answering", "publish_result", "restart_from_ended", "restart_from_published"}`，轉換對恰為 5 組（新增 `(ENDED, PREPARING)`、`(RESULT_PUBLISHED, PREPARING)`），仍為 `==` | T007 |
| T2 | `backend/tests/unit/test_phase.py::test_result_published_is_terminal` | 「結果已公布」沒有任何出邊 | 改名 `test_result_published_only_restarts_to_preparing`：`{p for p in P if P.RESULT_PUBLISHED.can_transition_to(p)} == {P.PREPARING}`；另新增斷言 `P.PREPARING` 與 `P.ANSWERING` 都不能轉到 `P.PREPARING` | T007 |

---

# 階段 1：基礎、重新開始與階段轉換

## Phase 1: Setup

- [x] T001 建立 `specs/005-export-and-restart/regression-baseline.md`：在尚未修改任何程式或測試時執行 `cd backend; uv run pytest -q`、`cd frontend; npm test`、`cd frontend; npm run build`，記錄 HEAD、總數與每個測試檔的數量（後端、前端各一張表）；另建「T1、T2 修訂前紀錄」表，記下兩個測試原本的名稱與斷言摘要，供 T044 比對；不記錄任何金鑰、金鑰路徑或環境變數值

---

## Phase 2: Foundational（所有 User Story 的前置）

- [x] T002 [P] 撰寫 `backend/tests/unit/test_service_account_scopes.py`：**檢查 Google 授權範圍**（不可用子字串比對，因為唯讀範圍 `…/spreadsheets.readonly` 也包含 `…/spreadsheets` 這段字串）：
  - **清單元素完全相等**：`"https://www.googleapis.com/auth/spreadsheets" in SCOPES` 以清單元素判斷（`SCOPES` 為 list，不先 join 成字串），且 `not any(s.endswith(".readonly") for s in SCOPES if "spreadsheets" in s)`；
  - **實際傳入的參數值**：以 `tests/fakes/service_account_key.py` 在 `tmp_path` 產生暫存假金鑰檔、monkeypatch 環境變數 `GOOGLE_APPLICATION_CREDENTIALS` 指向它（測試中不出現真實金鑰或真實路徑），並 monkeypatch `google.oauth2.service_account.Credentials.from_service_account_file` 攔截呼叫；呼叫 `ServiceAccountConfig.from_env()` 後斷言攔截到的 `scopes` 參數**值**含 `"https://www.googleapis.com/auth/spreadsheets"` 元素且沒有 `.readonly` 結尾的試算表範圍（不只是檢查「與 `SCOPES` 為同一物件」）；
  - **反向測試（證明測得到）**：以 monkeypatch 把 `service_account.SCOPES` 暫時換成 `["https://www.googleapis.com/auth/spreadsheets.readonly", "https://www.googleapis.com/auth/drive.metadata.readonly"]`，對同一組檢查函式斷言它回報失敗（例如把檢查寫成 `assert_has_write_scope(scopes)`，反向案例以 `pytest.raises(AssertionError)` 包住）
- [x] T003 [P] 撰寫 `backend/tests/unit/test_clear_and_export_state.py`：`QuestionBank.clear()` 後 `current()` 為 `None`、`get_question_count() == 0`；`SubmissionBook.clear()` 後沒有任何提交且下一筆 `RankingService.assign()` 回傳 `(1, 1)`；`ResultDecisionBook.clear()` 後 `all() == []` 且可再 `set()`（解除鎖定）；`ActivityExportState` 初始值與 `clear()` 後皆為 `csv_exported_at=None`、`writeback_in_progress=False`、`last_writeback=None`、`last_success_at=None`；`backend/app/domain/export.py` 的 `ExportRow`、`CellWrite`、`WritebackCell`、`WritebackPlan`、`LayoutMismatch`、`WritebackResult` 為 `frozen` dataclass，`WritebackStatus` 只有 `SUCCEEDED`、`FAILED`、`INTERRUPTED`
- [x] T004 執行 T002、T003：T003 應為紅燈；T002 的**正向測試本來就會通過**（目前 `SCOPES` 已含讀寫範圍，若未通過先修正 `SCOPES`），其**反向測試通過**（唯讀範圍被正確判為失敗）才是「測得到」的證明；結果記錄於 regression-baseline.md「紅燈紀錄」
- [x] T005 實作：`backend/app/domain/export.py`（欄位依 data-model.md：`ExportRow(question_number, group_code: str | None, cell_index: int | None, answer: str | None, rank: int | None, is_winner: bool, question_decision: str)`、`CellWrite(sheet_name, cell, text)`、`WritebackCell(question_number, cell_index, sheet_name, cell, answer, current_text: str | None)`、`WritebackPlan`、`LayoutMismatch(question_number, reason)`、`WritebackStatus`、`WritebackResult`（不變式：`SUCCEEDED` ⇒ `unwritten_cells == []`；`FAILED` ⇒ `written_cells == []`）、`WriteOutcomeUnknown` 例外）；`backend/app/services/export_state.py` 的 `ActivityExportState`；在 `question_bank.py`、`submission_book.py`、`result_confirmation.py` 新增 `clear()`；`backend/app/state.py` 新增 `export_state`；使 T003 綠燈
- [x] T006 [P] 在 `backend/app/errors.py` 的 `ERROR_TABLE` 新增（訊息原文依 contracts/http-api.md）：`RESULT_NOT_PUBLISHED` 409「結果公布後才能匯出或寫回」、`WRITEBACK_IN_PROGRESS` 409「已有寫回正在進行，請稍候」、`NOTHING_TO_WRITE` 409「沒有需要寫回的題目（所有題目皆為無人答對）」、`RESTART_NOT_ALLOWED` 409「只有搶答結束後才能重新開始」、`RESTART_BLOCKED` 409「匯入或寫回進行中，請稍後再試」；既有代碼不變

**Checkpoint**：T002、T003 綠燈；既有測試仍全部通過。

---

## Phase 3: User Story 3 — 老師重新開始一場活動（P2，階段 1 先做）

**Goal**：「已結束」或「結果已公布」時，一次持鎖清除題目、匯入來源、作答、判定、順位、匯出紀錄並回到「準備中」；組別、老師登入、學生身分與 token 不變。

**Independent Test**：完成一場並公布後重新開始，所有分頁 2 秒內顯示準備中；學生不重新加入即可在下一場作答。

### Tests（先寫，確認紅燈）

- [x] T007 [US3] 依上方修訂清單修訂 **T1、T2**（`backend/tests/unit/test_phase.py`），各加 `# 由 005 修訂：新增重新開始轉換（specs/005 FR-021）`；斷言維持 `==` 完全相等或更嚴格；其他測試函式一行不改
- [x] T008 [P] [US3] 撰寫 `backend/tests/unit/test_restart_service.py`（`pytest.mark.anyio`，以既有 helper 完成一場活動）：
  - **階段限制**：PREPARING、ANSWERING → `RESTART_NOT_ALLOWED`（附 `phase`），狀態完全不變；ENDED、RESULT_PUBLISHED → 成功回到 PREPARING；
  - **清除**：題庫（含試算表 ID 與版面）、所有提交、判定（含改選與標記）、匯出紀錄全部清空；之後匯入新題庫、開啟搶答並送出，**rank 與 received_seq 都重新從 1 開始**；判定可重新建立（已解除鎖定）；
  - **保留**：重新開始前先新增、改名、移除組別，重新開始後 `group_registry` 清單與名稱完全相同；老師與學生的 session 物件、token、`group_code`、WebSocket 參考都不變；
  - **互斥**：`import_service` 的「匯入進行中」為 True 時 → `RESTART_BLOCKED`；`export_state.writeback_in_progress` 為 True 時 → `RESTART_BLOCKED`；兩者皆不改變狀態；
  - **兩個分頁同時重新開始只成功一次**：以 `asyncio.gather` 同時呼叫兩次，恰 1 次成功、另 1 次 `RESTART_NOT_ALLOWED` 且 `phase == "PREPARING"`；重複 50 次皆成立；
  - **原子性**：以 monkeypatch 讓推送時檢查狀態，斷言推送前所有清除與轉換已完成（不會看到半清空狀態）
- [x] T009 [P] [US3] 撰寫 `backend/tests/api/test_restart_api.py`：`POST /api/activity/phase/restart` 的 200 `{"accepted": true, "phase": "PREPARING"}`、409 `RESTART_NOT_ALLOWED`（PREPARING、ANSWERING，附 `phase`）、409 `RESTART_BLOCKED`；學生 403 `FORBIDDEN`、無 token 401；重新開始後 `GET /api/questions/import-status` 的 `current` 為 `null`；**學生以原 token 呼叫 `GET /api/view` 仍為 200**，view 完全等於 `{"role": "student", "phase": "PREPARING", "group": <原組別>}`
- [x] T010 [P] [US3] 撰寫 `backend/tests/ws/test_restart_push.py`：2 個老師、3 個學生連線，重新開始後在 2 秒內——老師依序收到 `phase_changed`（PREPARING）→ `questions_updated`（`summary` 為 `null`）→ `view_updated`；學生依序收到 `phase_changed` → `view_updated`（view 完全等於準備中結構），**沒有** `kicked`、`questions_updated`，連線未關閉（之後送 `ping` 下一則為 `pong`）；重新開始被拒絕時沒有任何推送
- [x] T011 [US3] 執行 T007–T010 確認紅燈

### Implementation

- [x] T012 [US3] 在 `backend/app/domain/phase.py` 的 `TRANSITIONS` 新增 `restart_from_ended`（ENDED → PREPARING）與 `restart_from_published`（RESULT_PUBLISHED → PREPARING）；在 `backend/app/services/phase_manager.py` 新增「在已持有鎖時呼叫」的 `ActivityPhaseManager.restart_transition()`（data-model.md 與 sf5-class 使用同一名稱）（依目前階段選擇轉換、無對應轉換 → `RESTART_NOT_ALLOWED`），不另外取鎖；`open_answering`、`end_answering`、`publish_result` 行為不變
- [x] T013 [US3] 實作 `backend/app/services/restart.py` 的 `RestartService.restart()`：一次 `async with activity_lock` 內依 research R8：階段檢查 → 匯入或寫回進行中檢查 → `question_bank.clear()`、`submission_book.clear()`、`decision_book.clear()`、`export_state.clear()`（之間不 `await`）→ `restart_transition()` → `broadcaster.broadcast(notice)` → `broadcaster.broadcast_questions_cleared()`（新增於 `backend/app/services/broadcaster.py`：只送老師 `{"type": "questions_updated", "summary": null}`）→ `answer_broadcaster.push_views(all_sessions())`；不呼叫 `group_registry`、不移除任何 session；`backend/app/state.py` 建立 `restart_service`
- [x] T014 [US3] 在 `backend/app/api/routers/activity.py` 新增 `POST /api/activity/phase/restart`（`require_teacher`，回 `PhaseChangeResponse`）；執行 T007–T010 與全部既有測試至綠燈

## ✋ 檢查點 1（階段 1 結束）

- `cd backend; uv run pytest` 全部通過；被修改的既有測試只有 T1、T2。
- 重新開始可單獨以 API 與 WebSocket 驗證；可在此停下來審查。
- **前端尚未支援 `questions_updated` 的 `summary` 為 `null`（T039 才處理），請只用 API 與 WebSocket 驗證，不要用畫面操作重新開始。**

---

# 階段 2：CSV 匯出與寫回（後端）

## Phase 4: User Story 1 — 老師匯出結果 CSV（P1）

**Goal**：「結果已公布」時匯出長格式 CSV（BOM、防公式注入、中文檔名＋英數備援）。

**Independent Test**：題組版完成一場並公布，`GET /api/results/export.csv` 的位元組以 `csv.reader` 讀回，列數、欄位、順位、勝出標記與公布結果一致。

- [x] T015 [P] [US1] 撰寫 `backend/tests/unit/test_csv_export.py`：
  - `build_rows`：欄位順序「題號、組別、作答格序號、答案、搶答順位、是否勝出、本題判定」；只列有送出的組；無人送出的題 1 列（組別、序號、答案、順位為空，是否勝出「否」，本題判定「無人答對」）；有送出但標記「無人答對」的題各列皆「否」；排序為題目 → 順位 → 作答格；
  - `guard_formula`：contracts/csv-format.md 的 **12 個案例**全部參數化（`=SUM(A1:A3)`、`+1`、`-5`、`@cmd`、Tab 開頭、CR 開頭、LF 開頭、`=A1,"x"`、全形 `＝1`、`a=1`、組別 `-G1`、題號 `+1`）；
  - `to_csv_bytes`：前 3 位元組為 `EF BB BF`；列尾 `\r\n`；含逗號、雙引號、換行的欄位加雙引號且內部 `""`；以 `csv.reader` 讀回每列 7 欄；
  - `filename(now)`：固定時間回傳 `("搶答結果_20261125-143005.csv", "quiz-results_20261125-143005.csv")`；`content_disposition()` 完全等於 `attachment; filename="quiz-results_20261125-143005.csv"; filename*=UTF-8''%E6%90%B6%E7%AD%94%E7%B5%90%E6%9E%9C_20261125-143005.csv`
- [x] T016 [P] [US1] 撰寫 `backend/tests/api/test_export_api.py`：PREPARING、ANSWERING、ENDED 呼叫回 409 `RESULT_NOT_PUBLISHED`（附 `phase`）；學生 403、無 token 401；成功時 `Content-Type: text/csv; charset=utf-8`、`Content-Disposition` 完全等於預期（注入固定時鐘）、`Cache-Control: no-store`、本體以 BOM 開頭、列數符合 SC-001；匯出後老師收到含 `export.csvExportedAt` 的 `view_updated`、學生收不到任何訊息；兩個老師同時匯出得到相同內容；`export_state.writeback_in_progress` 為 True 時匯出仍成功（不被寫回阻擋）；`csv_exported_at` 在取得快照時記錄（contracts/http-api.md）；
  - **效能（SC-006）**：以 `FakeSheetsGateway.from_rows` 建立 100 題、10 組全部送出的活動並公布，從送出 `GET /api/results/export.csv` 到收到完整本體在 3 秒內；
  - **第二場不含第一場資料（SC-008、FR-026）**：第一場以組別 `Group1`、`Group2` 送出帶標記 `ROUND1-` 的答案並公布 → 重新開始 → 以另一份題庫（`from_rows` 建立、題號與作答格位置不同）進行第二場，只有 `Group3` 送出並公布 → 匯出 CSV：CSV 不含任何 `ROUND1-` 答案、不含第一場的題號，第一場送出的組別 `Group1`、`Group2` 不出現（寫回部分見 T024）
- [x] T017 [US1] 執行 T015、T016 確認紅燈
- [x] T018 [US1] 實作 `backend/app/services/csv_export.py`（`build_rows`、`guard_formula`、`to_csv_bytes`、`filename`、`content_disposition`；只用標準 `csv`、`urllib.parse.quote`；時鐘可注入），使 T015 綠燈
- [x] T019 [US1] 新增 `backend/app/api/routers/export.py` 的 `GET /api/results/export.csv`（`require_teacher`；鎖內取確認結果快照並記錄 `csv_exported_at`、鎖外組檔；推送老師 view）；`backend/app/services/view_projector.py` 老師 RESULT_PUBLISHED view 新增 `export` 區塊（`csvExportedAt`、`writeback`），學生 view 不變；在 `backend/app/main.py` 掛載；使 T016 綠燈

---

## Phase 5: User Story 2 — 老師把勝出答案寫回原 Google 試算表（P1）

**Goal**：寫回三段持鎖、RAW 寫入、版面比對、全有或全無、結果不明時逐格比對。

**Independent Test**：以 `FakeSheetsGateway` 完成一場並寫回，題 1 的 G5、G6 為勝出答案，其他儲存格不變；各種失敗皆不寫入任何格。

### Tests（先寫，確認紅燈）

- [x] T020 [P] [US2] 撰寫 `backend/tests/unit/test_fake_sheets_gateway_write.py`：`write_values` 批次原子性（任一目標工作表不存在 → 全部不套用）、寫入值一律存為字串、`writes_log` 記錄；失敗模式 `deny_edit`、`missing`、`no_access`、`unavailable`、`interrupt_before_apply`（未套用、拋 `WriteOutcomeUnknown`）、`interrupt_after_apply`（已套用、拋 `WriteOutcomeUnknown`）、`fail_reread`；版面輔助 `insert_rows`、`delete_rows`、`set_cell`、`delete_sheet` 會反映在下一次 `fetch_snapshot`；`block_until(event)` 讓呼叫在執行緒中等待，用來證明不持鎖
- [x] T021 [P] [US2] 撰寫 `backend/tests/unit/test_writeback_layout.py`（題組版匯入後改動假試算表，再執行寫回）：**插入列**（題 1 上方）、**刪除列**、**刪除工作表**、**題號移動**（題號搬到別列）、**作答格數改變**（某題少一個作答格或多一個）、題號文字改變、多出一題、無法辨識題號——每種皆 `FAILED` ＋ `LAYOUT_CHANGED`、`mismatches` 含正確題號與原因、`writes_log` 沒有任何套用的寫入；只改作答格內容、題目敘述或格式 → 版面相同、寫回成功
- [x] T022 [P] [US2] 撰寫 `backend/tests/unit/test_writeback_service.py`：
  - 計畫：將寫入的格與答案、`current_text`（非空計入 `overwrite_count`）、`skipped_questions`、`last_written_at`；沒有勝出題目 → `NOTHING_TO_WRITE`；非 RESULT_PUBLISHED → `RESULT_NOT_PUBLISHED`；
  - **RAW**：勝出答案 `=SUM(A1:A3)`、`001`、`1/2`、`TRUE`、`3.0`、多行答案（`"第一行\n第二行"`，換行保留）寫入後 `fetch_snapshot` 讀回的值完全相同（字串），**且不含前置單引號**（與 CSV 路徑對照）；合併儲存格寫入左上角；題組依題內順序對應、不互換；作答格以外與無人答對題的儲存格不變；
  - **全有或全無**：`deny_edit`、`missing`、`no_access`、`unavailable`、金鑰未設定 → `FAILED` 與對應 `error_code`、`unwritten_cells` 為全部、`writes_log` 無套用；`EDIT_PERMISSION_REQUIRED`、`NO_ACCESS` 附 `service_account_email`；
  - **結果不明的逐格比對**：`interrupt_before_apply` → `INTERRUPTED`、`written_cells == []`；`interrupt_after_apply` → `INTERRUPTED`、`written_cells` 為全部；部分格事先已等於答案時正確分類；`fail_reread` → 全部列為未確認；不自動還原；
  - **冪等**：成功後再寫回一次，試算表內容相同、`last_written_at` 更新；
  - 所有 `message` 等於 contracts/http-api.md 的原文，且不含金鑰內容、金鑰路徑、試算表 ID
- [x] T023 [P] [US2] 撰寫 `backend/tests/unit/test_writeback_locking.py`（`pytest.mark.anyio`）：
  - **三段持鎖**：讓假 gateway 在 `write_values`（與另一案例在 `fetch_snapshot`）以 `block_until(event)` 停住；此時 `activity_lock` 未被持有（`state.activity_lock.locked()` 為 False），且其他動作在 0.5 秒內完成——匯出 CSV 成功、組別人數推送可執行、`state.restart_service.restart()` 立即回 `RESTART_BLOCKED`（不是等待）；放行後寫回正常完成；
  - **旗標必定清除**：成功、各種 `FAILED`、`INTERRUPTED`、gateway 拋出非預期例外（例如 `RuntimeError`）之後，`writeback_in_progress` 皆為 False，且之後可再次寫回；
  - **非預期例外（`WRITEBACK_INTERNAL_ERROR`）**：第二段拋出非預期例外時，API 回 500 `WRITEBACK_INTERNAL_ERROR`「寫回時發生未預期的錯誤，未確認是否已寫入」（不含例外內容、金鑰或路徑）；同時 `last_writeback` 記錄為 `status = INTERRUPTED`、`error_code = WRITEBACK_INTERNAL_ERROR`、`written_cells = []`、`unwritten_cells` 為全部（結果不明，不重讀）；清除旗標並推送老師 view（老師分頁顯示此結果）；
  - **兩個分頁同時寫回只成功一次**：在第一個寫回停住時發出第二個 → 409 `WRITEBACK_IN_PROGRESS`；以 `asyncio.gather` 同時發出兩次，重複 20 次恰 1 次進入第二段；
  - **與重新開始互斥**：寫回進行中重新開始 → `RESTART_BLOCKED`；寫回結束後重新開始成功；重新開始已完成後才到達的寫回 → `RESULT_NOT_PUBLISHED`
- [x] T024 [P] [US2] 撰寫 `backend/tests/api/test_writeback_api.py` 與 `backend/tests/ws/test_writeback_push.py`：`GET /api/writeback/plan`（含讀取失敗時 200 ＋ `readError`）、`POST /api/writeback`（開始前拒絕的 409 與開始後一律 200 ＋ `WritebackResult`）、`GET /api/writeback/status`；學生 403、無 token 401；寫回開始時老師收到 `export.writeback.inProgress == true`、結束後 2 秒內兩個老師分頁都收到 `last`；**寫回停在第二段時老師重新 `auth`（模擬重新整理）**，第一則 `snapshot.view.export.writeback.inProgress` 為 `true`，放行後收到 `last`；**第二場寫回不含第一場資料（SC-008）**：沿用 T016 的兩場情境（第一場答案帶 `ROUND1-`、重新開始後換題庫），第二場公布後寫回，`writes_log` 的寫入目標只有第二場題庫的作答格、內容不含 `ROUND1-`，且計畫的 `lastWrittenAt` 為 `null`（匯出紀錄已清除）；學生在整個過程收不到任何訊息；**學生在四個階段、三種通道（HTTP、WebSocket、重新連線快照）的 view 都不含 `export` 鍵**；失敗回應中不含金鑰內容、金鑰路徑（以測試用假金鑰的路徑與內容字串搜尋）
- [x] T025 [US2] 執行 T020–T024 確認紅燈

### Implementation

- [x] T026 [US2] 擴充 `backend/tests/fakes/fake_sheets_gateway.py`（contracts/sheets-gateway-write.md）：可變狀態、`write_values`（`threading.Lock` 內先驗證後一次套用、值存字串）、失敗模式、版面輔助、`writes_log`、`block_until`；**建構子與 `from_xlsx`、`from_rows` 的參數只增不改，新參數皆有預設值且預設行為等同現在**（子功能 2 既有測試不需修改即通過）；既有讀取行為與既有測試結果不變；使 T020 綠燈
- [x] T027 [US2] 在 `backend/app/integrations/sheets_gateway.py` 的 Protocol 新增 `write_values(ref, writes)`；先撰寫 `backend/tests/unit/test_google_sheets_write.py`（以假的 `service` 物件攔截呼叫，確認紅燈）：`values().batchUpdate` 只呼叫一次、`valueInputOption == "RAW"`、range 為 `'工作表'!A1`（名稱內 `'` 重複）、HTTP 404／403（無權限、只有檢視）／429／5xx 對應 `ImportError` 代碼、連線類例外轉 `WriteOutcomeUnknown`、金鑰未設定不送請求；再於 `backend/app/integrations/google_sheets.py` 實作至綠燈（日誌不含金鑰、路徑與寫入內容）
- [x] T028 [US2] 實作 `backend/app/services/writeback.py` 的 `WritebackService`：`prepare_plan()`（短暫持鎖取計畫、鎖外讀目前內容）、`execute()` 三段（A 持鎖：階段、旗標、`NOTHING_TO_WRITE`、建立不可變計畫、設旗標、推送；B 不持鎖：`ensure_editable` → `fetch_snapshot` → `parse` → `verify_layout`（research R4 比對表）→ `write_values`，連線類例外 → 重讀逐格比對；C 持鎖於 `finally`：記錄結果、清旗標、推送）；不寫死任何儲存格；寫入值不經過 `guard_formula`；`backend/app/state.py` 建立 `writeback_service`；使 T021–T023 綠燈
- [x] T029 [US2] 在 `backend/app/api/routers/export.py` 新增 `GET /api/writeback/plan`、`POST /api/writeback`、`GET /api/writeback/status`（`require_teacher`）；`view_projector.py` 的 `export.writeback` 區塊；使 T024 與全部既有測試綠燈

---

## Phase 6: User Story 4 — 不同格式的 Guided Notes 都能正確匯出與寫回（P2）

- [x] T030 [P] [US4] 撰寫 `backend/tests/api/test_export_formats.py`：以 `FakeSheetsGateway.from_xlsx` 的**單題版**與**格式變化版**範本各完成一場並公布：CSV 題號為試算表原寫法、單題版每題作答格序號皆為 1；寫回位置——單題版 `G5`、`G7`、`G9`、`G11`、`G13`、`G15`，格式變化版只寫入工作表「練習」的 `E3`–`E6`、工作表「說明」完全不變；題組版合併儲存格寫入左上角；先確認紅燈或通過情形
- [x] T031 [US4] 若 T030 未全部通過，修正 `csv_export.py` 或 `writeback.py`（不得寫死儲存格或工作表名稱），直到綠燈

## ✋ 檢查點 2（階段 2 結束）

- `cd backend; uv run pytest` 全部通過；被修改的既有測試只有 T1、T2。
- 匯出、寫回、重新開始的後端行為可只用 API、WebSocket 與 `FakeSheetsGateway` 驗證；可在此停下來審查。
- **前端尚未支援 `questions_updated` 的 `summary` 為 `null`、也還沒有匯出與寫回畫面（階段 3 才做），請只用 API 與 WebSocket 驗證，不要用畫面操作。**

---

# 階段 3：前端、既有規定標註、回歸、人工驗證模板、圖表一致性

## Phase 7: 前端（先寫測試，確認紅燈）

- [x] T032 [P] 撰寫 `frontend/src/sync/questionsCleared.test.ts`（新檔，不修改既有 `PhaseSyncClient.test.ts`）：收到 `{"type": "questions_updated", "summary": null}` 不拋錯，`onQuestionsUpdated` 收到 `null`，`SessionProvider` 的 `questions` 變為 `null`，匯入畫面不再顯示上一場題號
- [x] T033 [P] [US3] 撰寫 `frontend/src/features/results-export/RestartButton.test.tsx`：「重新開始」只在 ENDED、RESULT_PUBLISHED 可用，PREPARING、ANSWERING 停用；按下先顯示 `role="dialog"` 確認提示（一則，含將清除的內容與「此操作無法復原」）；**取消不送請求、畫面不變**；確認才 `POST /api/activity/phase/restart`；伺服器回 `RESTART_BLOCKED`、`RESTART_NOT_ALLOWED` 時顯示訊息
- [x] T034 [P] [US3] 撰寫 `frontend/src/features/student-activity/StudentAfterRestart.test.tsx`：學生在 RESULT_PUBLISHED 畫面收到 `phase_changed`（PREPARING）與準備中的 `view_updated` 後，仍顯示原組別（`student-group`）與「準備中」，不回到加入畫面、不顯示上一場結果
- [x] T035 [P] [US1] 撰寫 `frontend/src/features/results-export/downloadFilename.test.ts` 與 `ExportCsvButton.test.tsx`：解析 `Content-Disposition`（`filename*` 優先、只有 `filename` 時用備援、都沒有時用預設）；匯出以 `fetch` 帶 `Authorization: Bearer` 取得、轉 `Blob`、以暫時 `<a download>` 觸發，檔名為中文檔名；按鈕只在 RESULT_PUBLISHED 可用；不寫入 localStorage／sessionStorage／Cookie
- [x] T036 [P] [US2] 撰寫 `frontend/src/features/results-export/WritebackPanel.test.tsx`：確認畫面列出將寫入的格、將被覆蓋的格與目前內容、「無人答對、不寫入」的題號；**取消不送 POST**；寫回進行中顯示「寫回中」並停用按鈕；`SUCCEEDED` 顯示「已寫回 n 題、m 個儲存格」；`FAILED` 顯示訊息（`LAYOUT_CHANGED` 列出不符題號與原因、`EDIT_PERMISSION_REQUIRED` 顯示服務帳戶 email）；`INTERRUPTED` 列出已寫入與未確認的格並提示再寫回一次（含 `WRITEBACK_INTERNAL_ERROR`）；`WRITEBACK_IN_PROGRESS` 顯示訊息；計畫的 `lastWrittenAt` 不為 `null` 時確認畫面顯示「已於 hh:mm 寫回過」（本機時間）；其他老師分頁收到 view 更新後顯示相同結果；全部以純文字顯示
- [x] T037 [P] 撰寫 `frontend/src/features/results-export/noUnsafeHtmlExport.test.ts`（新檔）：以 `?raw` 讀取本功能新元件原始碼，斷言不含 `dangerouslySetInnerHTML`、`innerHTML`、`localStorage`、`sessionStorage`、`document.cookie`
- [x] T038 執行 T032–T037 確認紅燈

## Phase 8: 前端實作

- [x] T039 修改 `frontend/src/api/types.ts`（`questions_updated.summary` 可為 `null`、老師 view 的 `export` 區塊、`WritebackPlan`、`WritebackResult`）、`frontend/src/sync/PhaseSyncClient.ts`、`frontend/src/api/http.ts`（`downloadCsv`、`getWritebackPlan`、`postWriteback`、`postRestart`）；使 T032 綠燈
- [x] T040 [US1] 實作 `frontend/src/features/results-export/downloadFilename.ts` 與 `ExportCsvButton.tsx`，使 T035 綠燈
- [x] T041 [US2] 實作 `frontend/src/features/results-export/WritebackPanel.tsx` 與 `WritebackPlanDialog.tsx`，使 T036 綠燈
- [x] T042 [US3] 實作 `frontend/src/features/results-export/RestartButton.tsx` 與 `ResultsExportPanel.tsx`，放入 `frontend/src/features/teacher-console/TeacherConsole.tsx`（已結束與結果已公布時顯示；不修改 `PhaseControls`）；使 T033、T034、T037 綠燈；執行 `npm test` 與 `npm run build` 全部通過

---

## Phase 9: Polish & 收尾

- [x] T043 [P] 依 research R11 在既有文件標註「由 005 修訂」（只加標註與一句說明，不改寫原文）：D1 `specs/001-login-group-phase-sync/spec.md`（Clarifications 重新開始、FR-013、Assumptions）、D2 `data-model.md` 階段表、D3 `research.md` 轉換表段落、D4 `specs/004-answering-and-results/spec.md` Edge Cases「公布後」、D5 `specs/004-answering-and-results/plan.md` Constraints、`research.md` R9、`data-model.md` 狀態圖、D6 `specs/002-guided-notes-import/contracts/websocket.md` `questions_updated`；以 `git grep "由 005 修訂"` 確認 D1–D6 都有。**子功能 1 的 `plan.md`（第 92 行「結果已公布為終止階段」）與 `tasks.md`（T008、T022 的描述）屬歷史紀錄，不修改也不標註**
- [x] T044 回歸檢查：執行後端、前端全部測試與 `npm run build`，在 `regression-baseline.md` 記錄完成後數量與新增測試檔，逐檔比對既有測試數量不減少；執行 `git diff --name-status main -- backend/tests "frontend/src/**/*.test.*"`，確認被修改（`M`）的既有測試檔**只有** `backend/tests/unit/test_phase.py`（`backend/tests/fakes/fake_sheets_gateway.py` 為測試替身、列為預期修改另行說明）；**另外逐檔列出依賴 `FakeSheetsGateway` 的子功能 2 與 2 補充測試檔**（以 `git grep -l "FakeSheetsGateway\|fake_gateway" backend/tests` 找出，例如 `test_import_service.py`、`test_import_in_progress_flag.py`、`test_import_vs_open_answering_race.py`、`test_import_errors.py`、`test_questions_api.py`、`test_question_descriptions*.py`），確認每檔的測試數量與 T001 基準相同且全部通過；再以 `git diff main -- backend/tests/unit/test_phase.py` 對照 T001 的「T1、T2 修訂前紀錄」，確認只動了 T1、T2 且仍為完全相等或更嚴格的斷言、都有 `# 由 005 修訂`；前端既有測試一行未改
- [x] T045 [P] 機敏資料檢查：`test_no_secrets_leak.py`、`noBrowserStorage.test.tsx`、`test_no_cookies.py` 未修改且通過；`T002` 授權範圍測試通過；以 `git grep` 確認新程式、測試與文件沒有金鑰內容、金鑰檔路徑、`private_key` 或真實試算表 ID
- [x] T046 [P] 建立 `specs/005-export-and-restart/manual-verification.md`：檔首註明「此任務完成且全部通過前，不可合併子功能 5 的 PR」與「**驗證前須先依 quickstart.md §1 複製一份測試用試算表**（題組版、單題版、格式變化版各一份，分享給服務帳戶並給予編輯者權限；不得使用正式講義）」；複製 quickstart.md §3 的執行紀錄表（執行者、是否熟悉本系統、開始／結束時間、總耗時須在 15 分鐘內、試算表副本名稱）與 M1–M17 表格；**只留模板，所有結果欄位空白**
- [ ] T047 【由人執行，不可由 AI 填寫】先依 quickstart.md §1 複製測試用試算表，再依 `manual-verification.md` 以真實 Google 試算表與多個瀏覽器分頁逐步執行 M1–M17，填寫實際結果、計時、通過、執行者／日期與執行紀錄；紀錄與截圖不得含金鑰內容、金鑰路徑或試算表 ID；**完成且全部通過前不可合併 PR**
- [x] T048 圖表與程式碼一致性驗證（constitution 原則 VIII，最後執行）：依 quickstart.md §4 逐項比對 `diagrams/sf5-class.puml`、`sf5-sequence.puml`、`system-component.puml`、`sf1-class.puml` 與程式碼（類別與方法名稱、寫回三段持鎖、重新開始的檢查順序／清除與保留項目／推送順序、錯誤代碼、轉換表）；有差異則改程式或改圖，執行 `java -jar plantuml.jar "./diagrams/*.puml"` 重新產圖，確認**每張 PNG 的寬與高都小於 4096 px**、圖中沒有方框字元；結果寫入 `specs/005-export-and-restart/diagram-consistency.md`

## ✋ 檢查點 3（PR 前）

- 前後端測試與建置全部通過；被修改的既有測試只有 T1、T2；D1–D6 已標註；圖表一致；T047 由人完成後才可合併 PR。

---

## Dependencies & Execution Order

```text
T001 → Phase 2（T002–T006）→ US3（T007–T014）→ ✋1
     → US1（T015–T019）→ US2（T020–T029）→ US4（T030–T031）→ ✋2
     → 前端測試（T032–T038）→ 前端實作（T039–T042）
     → 收尾（T043–T047）→ T048（最後）→ ✋3
```

- US3 只依賴 Phase 2；US1 依賴 Phase 2 與 `ViewProjector` 的 `export` 區塊（T019 建立）；US2 依賴 US1 的 router 與 view 區塊；US4 依賴 US1、US2。
- T023 的「與重新開始互斥」依賴 US3（T013）。
- 前端各 story 依賴對應的後端 story 與 T039。
- T047 必須在 T046 之後、PR 合併之前由人完成；T048 在所有實作完成後執行。

## Parallel Examples

- Phase 2：T002、T003、T006 可同時進行。
- US3：T008、T009、T010 分屬不同測試檔，可同時撰寫。
- US1：T015、T016 可同時撰寫。
- US2：T020–T024 可同時撰寫。
- 前端：T032–T037 可同時撰寫。
- 收尾：T043、T045、T046 可平行。

## Implementation Strategy

1. **檢查點 1**：重新開始與階段轉換完成，可在同一次執行中進行多場活動（後端）。
2. **檢查點 2**：CSV 與寫回後端完成，所有 Google 失敗情境以 `FakeSheetsGateway` 驗證，三份範本皆可匯出與寫回。
3. **檢查點 3**：前端畫面、既有文件標註、回歸、人工驗證模板與圖表一致性；人工驗證由人完成後才合併。

---

## Phase 7：人工驗證 M5 發現的修訂 — 子功能 2 作答格定位（T049–T056）

**原因**：人工驗證 M5 發現題組範本「作答」標題是 `G4:H4` 合併、題 1、2 的每列是「G 欄小題標號＋H 欄空白格」，解析器把 `G5` 判成作答格，寫回會蓋掉標號、答案也沒進空白格。
規則與範圍見 [contracts/changes-to-002.md](./contracts/changes-to-002.md)。修訂在 005 分支進行；002、003 的相關文件標註「由 005 修訂」。

- [X] T049 [P] 文件修訂（用 Edit／Write，標註「由 005 修訂」）：新增 `contracts/changes-to-002.md`；002 `spec.md`（Clarifications 作答格、邊界情況兩處、FR-012、作答格實體）、`data-model.md`（`SheetLayout.answer_end_column`、`AnswerCell.cell`）、`research.md` R9、`samples/README.md`；003 `spec.md`（Independent Test、情境 1、題組的敘述）、`data-model.md`（敘述對應表）；005 `spec.md`（Independent Test、情境 2、已有內容邊界情況）、`quickstart.md` 與 `manual-verification.md` 的 M5、M8（題組版題 1、2 → H5、H6、H8、H9；題 3、4 仍是 G11、G13，結果欄維持空白）
- [X] T050 先寫測試並確認紅燈（`backend/tests/unit/test_guided_notes_parser.py`、`test_writeback_service.py` 或 `test_writeback_layout.py`）：標號加空白、合併、單欄、多欄範圍；標號格式邊界（`（1）`、`(1)`、`（a）`、`（一）` 算；`1`、`1.`、答案文字 `1` 不算）；寫回後重新解析仍穩定（連續兩次寫回都成功、`verify_layout` 不誤報）；標號寫回後仍保留；格式變化版與單題版結果不變
- [X] T051 修改 `backend/app/domain/question.py`（`SheetLayout.answer_end_column`）與 `backend/app/services/guided_notes_parser.py`（作答欄範圍、小題標號判斷、每列目標格）；API 的 `answerColumn` 不變
- [X] T052 既有測試只修訂題組範本題 1、2 的位置斷言（`G5`、`G6`、`G8`、`G9` → `H5`、`H6`、`H8`、`H9`），逐檔先確認是字面值或從範本讀出，加註 `# 由 005 修訂`；不放寬其他斷言、不刪除或 skip；以 `git diff` 列出逐處清單
- [X] T053 突變檢查（各做一次、確認有測試轉紅、以 Edit 還原並比對 sha256）：(1) 標號判斷改看右格是否空白；(2) 標號格式放寬到 `1` 或 `1.`；(3) 目標格改回標號格；(4) 合併範圍不取左上角；(5) 單欄範本也套用標號規則；(6) 標號判斷改成看內容是否為空
- [X] T054 全部後端（1003＋新增）與前端（267）測試通過；`npm run build` 通過；PlantUML 圖表若提到 G5／G6 或作答格定位則同步，重新產生 PNG（寬高 < 4096 px）；結果記入 `diagram-consistency.md`
- [X] T055 更新 `regression-baseline.md`（Phase 7 測試數量與既有測試修訂清單）
- [ ] T056 **（人完成）** 重做受影響的人工驗證：005 M5、M8（以及用到題組版位置的其他項）、002 M4、M5、003 的敘述對應；結果記入各自的 manual-verification，不由 Claude 填寫

---

## Phase 8：人工驗證發現的修訂 — CSV 答案欄的 Excel 型別防護（T057–T064）

**原因**：人工驗證 M3、M4 後發現：CSV 以 Excel 直接開啟時，答案 `1/2` 顯示為 `2-Jan`、`5/5/5` 顯示為 `5/5/2005`、`001` 顯示為 `1`。這是 Excel 開啟 CSV 的自動型別轉換，檔案內文字正確；寫回 Google 試算表為 RAW，不受影響。
規則見 [contracts/csv-format.md](./contracts/csv-format.md)「Excel 型別轉換防護」。取捨與先前接受的 `'-5` 一致：這類答案在 CSV 中顯示成帶單引號的文字。

- [X] T057 [P] 文件修訂（用 Edit，標註「由 005 修訂」）：`spec.md`（Clarifications、邊界情況、FR-008、Assumptions）、`contracts/csv-format.md`（規則、範例、測試案例）、`data-model.md`（CSV 欄位表）、`research.md` R6、`plan.md`（CSV 列）、`quickstart.md` 與 `manual-verification.md` 新增 M18（結果欄位維持空白）；圖表 `sf5-class.puml`、`sf5-sequence.puml`、`system-component.puml` 同步
- [X] T058 先寫測試並確認紅燈（`backend/tests/unit/test_csv_excel_guard.py`；寫回對照案例加在 `test_writeback_service.py`）：加單引號的案例（`1/2`、`5/5/5`、`001`、`007`、`00`、`1-2`、`2026-11-26`、`3:30`、`1e5`、`2.5E-3`、20 位數字、前後有空白的 `001`）；不加的案例（`42`、`3.14`、`0`、`作業系統`、`1/2 是對的`、`=1+1`、`-5` 不重複加、Tab 開頭的 `001` 只有一個單引號）；題號、組別欄不受影響；寫回路徑 `001`、`1/2` 原樣寫入
- [X] T059 實作 `backend/app/services/csv_export.py`：`guard_excel_text`、`guard_answer`；`to_csv_bytes` 只對答案欄使用；`writeback.py` 不修改
- [X] T060 既有測試只在規則必然改變的地方修訂並加註 `# 由 005 修訂`；不放寬、不刪除、不 skip（以 `git diff` 列出）
- [X] T061 突變檢查（各做一次、確認有測試轉紅、以 Edit 還原並比對 sha256）：(1) 規則套用到題號欄；(2) 漏掉前導零；(3) 漏掉斜線日期；(4) 漏掉冒號時間；(5) 漏掉科學記號；(6) 一般整數 `42` 也被加單引號；(7) 寫回路徑誤用此規則；(8) 已被防注入處理的答案又被重複加單引號
- [X] T062 全部後端（1052＋新增）與前端（267）測試通過；圖表若提到 CSV 規則一併更新並重新產生 PNG（寬高 < 4096 px）
- [X] T063 更新 `regression-baseline.md`（Phase 8 測試數量與既有測試修訂清單）與 `diagram-consistency.md`
- [ ] T064 **（人完成）** 重做人工驗證 M18（以及重看 M3、M4 的 Excel 顯示）；結果記入 `manual-verification.md`，不由 Claude 填寫
