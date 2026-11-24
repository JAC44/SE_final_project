# Tasks: 子功能 3＋4 — 搶答流程與結果確認

**Input**: `specs/004-answering-and-results/` 的 plan.md、spec.md、research.md、data-model.md、contracts/、quickstart.md，以及 `diagrams/sf34-*.puml`

**Tests**: 採 TDD：每個 User Story 先寫測試並確認紅燈，再實作。

**Organization**: 依 User Story 分組；實作分成三個可獨立停下來檢查的階段：

| 階段 | 內容 | 任務 | 停止點 |
|------|------|------|--------|
| 階段 1 | 基礎、題目下發（US1）、送出與順位（US2）、學生端資訊隔離（US3：準備中／搶答中／已結束）——後端 | T001–T027 | ✋ 檢查點 1 |
| 階段 2 | 老師檢視（US4）、結果確認與公布（US5）、隔離矩陣擴充到老師端與結果已公布（US3）、重新整理一致性（US6）——後端 | T028–T039 | ✋ 檢查點 2 |
| 階段 3 | 前端（US1–US6）與收尾 | T040–T060 | ✋ 檢查點 3（PR 前） |

共 60 個任務。

## Format: `[ID] [P?] [Story] Description`

- **[P]**：可平行（不同檔案、不依賴未完成任務）
- **[Story]**：所屬 User Story（US1–US6，對應 spec.md）

## 既有測試的修訂清單（只有這 5 處，皆保持完全相等或更嚴格的斷言）

子功能 1、2、2 補充的其他測試**一行不改**且必須全部通過；不可為了通過而放寬既有斷言。以下修訂在測試中各加一行註解
`# 由 004 修訂：<原因>`；T001 先記錄這 5 個測試的原名稱與原斷言摘要，T055 以 `git diff` 對照逐一確認，並確認沒有其他既有測試被修改。

| # | 檔案與測試 | 原斷言 | 修訂後 | 原因 | 任務 |
|---|------------|--------|--------|------|------|
| E1 | `backend/tests/api/test_activity.py::test_no_publish_result_endpoint` | `publish-result` 回 404 | 改名為 `test_publish_result_requires_ended`：準備中呼叫回 409 `INVALID_TRANSITION`、`error.phase == "PREPARING"` | 子功能 1 預留的端點由本功能提供（spec FR-026） | T033 |
| E2 | `backend/tests/ws/test_student_channel.py`（第 19 行的 snapshot） | `== {type, role, phase, group}` | 仍為 `==`，加上 `"view": {"role": "student", "phase": "PREPARING", "group": "Group4"}` | `snapshot` 新增 `view`（contracts/websocket.md） | T010 |
| E3 | `backend/tests/ws/test_ws_channel.py`（第 32 行的 snapshot） | `== {type, role, phase, group}` | 仍為 `==`，加上 `"view": {"role": "student", "phase": "PREPARING", "group": "Group2"}` | 同上 | T010 |
| E4 | `backend/tests/ws/test_questions_updated.py::test_teacher_snapshot_is_unchanged_by_questions` | `set(snap) == {type, role, phase, groups}` | `set(snap) == {type, role, phase, groups, view}`，並新增 `snap["view"] == {"role": "teacher", "phase": "PREPARING"}`（題目仍不在 snapshot 中） | 同上 | T010 |
| E5 | `backend/tests/ws/test_phase_broadcast.py::test_broadcast_to_all_within_2_seconds` | 每次轉換後只讀 1 則 `phase_changed` | 每次轉換後先斷言 `phase_changed`，再斷言下一則為 `view_updated` 且 `view.phase` 相同（2 秒內仍成立） | 階段變更後多推送 `view_updated`（research R7） | T010 |

---

# 階段 1：基礎、題目下發、送出與順位（後端）

## Phase 1: Setup

- [ ] T001 建立回歸基準 `specs/004-answering-and-results/regression-baseline.md`：在尚未修改任何程式或測試時執行 `cd backend; uv run pytest -q`、`cd frontend; npm test`、`cd frontend; npm run build`，記錄 HEAD、總數與**每個測試檔的測試數量**（後端、前端各一張表）；另建「E1–E5 修訂前紀錄」表，逐列記下下方修訂清單 5 個測試的檔案、**原本的測試名稱**與**原斷言摘要**（例如 E1 `test_no_publish_result_endpoint`：`publish-result` 回 404），供 T055 逐一比對；不記錄任何金鑰或環境變數值

---

## Phase 2: Foundational（所有 User Story 的前置）

- [ ] T002 [P] 建立前後端共用的字數測試案例 `backend/tests/fixtures/grapheme_cases.json`：每筆 `{ "name", "text", "expected" }`，`text` 以 JSON `\u` 跳脫寫出碼位，內容逐列對應 `contracts/http-api.md` §字數計算：`中文，答案。`=6、`ABC def`=7、`👍`=1、`👍🏽`=1、家庭 `👨‍👩‍👧‍👦`（7 碼位）=1、`👩🏽‍💻`=1、`🏴󠁧󠁢󠁥󠁮󠁧󠁿`=1、鍵帽 `1️⃣`=1、`❤️`=1、`e`＋U+0301=1、U+1100 U+1161 U+11A8=1、`🇹🇼🇯🇵`=2、單一 `🇹`=1、`a\r\nb`=3；另以 `"repeat"` 欄位描述長字串：200 個家庭表情=200、199 個「中」＋`👍🏽`=200、201 個「中」=201
- [ ] T003 [P] 撰寫 `backend/tests/unit/test_text_length.py`：參數化讀取 T002 的所有案例斷言 `count_graphemes(text) == expected`；另測空字串=0、純組合字元開頭（`́a`）=2 不拋例外
- [ ] T004 [P] 撰寫 `backend/tests/unit/test_answer_domain.py`：`MAX_ANSWER_LENGTH == 200`；`normalize_answer()` 把 `\r\n`、`\r` 換成 `\n` 後 `strip()`（含 `　`、Tab、換行），中間空白與換行保留、不做 NFKC（全形「，」「Ａ」原樣）；`Answer`、`Submission`、`ResultDecision` 為 `frozen` dataclass（指派屬性拋 `FrozenInstanceError`）；`DecisionKind` 只有 `WINNER`、`NO_CORRECT`
- [ ] T005 執行 T003、T004 確認紅燈（模組不存在或斷言失敗），記錄於 regression-baseline.md「紅燈紀錄」
- [ ] T006 [P] 實作 `backend/app/domain/text_length.py` 的 `count_graphemes(text) -> int`（research R4 的 9 條規則，只用 `unicodedata` 標準程式庫，不新增相依套件），使 T003 通過
- [ ] T007 [P] 實作 `backend/app/domain/answer.py`：`MAX_ANSWER_LENGTH = 200`、`normalize_answer()`、`Answer(sub_index, text)`、`Submission(question_number, group_code, answers, submitted_by, received_seq, rank, received_at)`、`DecisionKind`、`ResultDecision(question_number, kind, winner_group, is_default)`、`ConfirmedResult`（皆 `frozen=True`，欄位依 data-model.md），使 T004 通過
- [ ] T008 [P] 在 `backend/app/errors.py` 的 `ERROR_TABLE` 新增 contracts/http-api.md 的代碼與訊息原文：`STUDENT_ONLY` 403「只有學生可以送出答案」、`ANSWERING_NOT_OPEN` 409「搶答尚未開始，無法送出」、`ANSWERING_CLOSED` 409「搶答已結束，無法送出」、`QUESTION_NOT_FOUND` 404「題號不存在」、`ALREADY_SUBMITTED` 409「本組已送出此題，不可修改」、`CELL_COUNT_MISMATCH` 422「作答格數量不符，請重新整理後再送出」、`INCOMPLETE_ANSWER` 422「第 {格號} 格尚未填寫」、`ANSWER_TOO_LONG` 422「第 {格號} 格超過 200 字」、`DECISION_LOCKED` 409「目前階段為「{階段}」，無法變更判定」、`GROUP_NOT_SUBMITTED` 422「只能選擇有送出此題答案的組別」；在 `backend/app/deps.py` 新增 `require_student`（非學生回 `STUDENT_ONLY`），既有代碼與 `require_teacher` 不變

**Checkpoint**：T003、T004 綠燈；既有測試仍全部通過。

---

## Phase 3: User Story 1 — 搶答中學生收到題目（P1）🎯 MVP

**Goal**：開啟搶答後學生收到題號、作答格數、各格敘述；準備中收不到；搶答中加入或重連立即收到。

**Independent Test**：以題組版範本匯入，30 個學生連線，開啟搶答後 2 秒內每個學生收到含 4 題的 `view_updated`；新加入者的 `snapshot.view` 含題目。

### Tests（先寫，確認紅燈）

- [ ] T009 [P] [US1] 撰寫 `backend/tests/unit/test_view_projector.py` 的 US1 部分：以 `FakeSheetsGateway.from_xlsx`（題組版範本）匯入後建立 `ViewProjector`；學生 PREPARING 的 view **完全等於** `{"role","phase","group"}` 三鍵；學生 ANSWERING 的 `questions` 依題目順序、每題 `number`、`cellCount`、`cells[{index, description, descriptionTruncated}]`，題 1 兩格的 description 等於 C5、C6 原文；空敘述為 `""`；序列化 JSON 不含 `cell`、`sheetName`、`spreadsheetId`、`numberCell` 字串；老師 PREPARING 的 view 等於 `{"role": "teacher", "phase": "PREPARING"}`；**另以參數化案例對格式變化版範本**（`specs/002-guided-notes-import/samples/` 的格式變化表單）執行相同斷言：題數、題號、每題 `cellCount` 與敘述（E3←B3 … E6←B6）皆取自題庫，不寫死欄位或列號（constitution 原則 IV）
- [ ] T010 [US1] 撰寫 `backend/tests/ws/test_question_release.py`：1 老師＋30 學生連線，開啟搶答後每個學生依序收到 `phase_changed` 與含 `questions` 的 `view_updated`，全部在 2 秒內（SC-001）；搶答中 `POST /api/students/join` 後的第一則 `snapshot.view` 含題目；同一 token 斷線後重新 `auth` 的 `snapshot.view` 與 `GET /api/view` 回應相同；**200 題計時案例**：以 `FakeSheetsGateway.from_rows` 建立 200 題（每題 1–2 格、敘述各 100 字）的題庫，1 老師＋30 學生連線，開啟搶答後每個學生在 2 秒內收到含 200 題的 `view_updated`（plan Scale/Scope）。**同時依上方修訂清單完成 E2–E5**（保持 `==` 完全相等或更嚴格，加註 `# 由 004 修訂`）
- [ ] T011 [US1] 執行 T009、T010 與 E2–E5 確認紅燈

### Implementation

- [ ] T012 [US1] 建立 `backend/app/services/view_projector.py` 的 `ViewProjector.project(session) -> dict`：以白名單逐欄組裝（research R6、contracts/view-projection.md）；本任務完成學生 PREPARING、ANSWERING 的 `questions`（暫無 `ownSubmissions`）、ENDED 的 `awaitingConfirmation: true`，以及老師 PREPARING；`QuestionBank.current()` 為 `None` 時 `questions` 為 `[]`
- [ ] T013 [US1] 在 `backend/app/services/broadcaster.py` 新增 `AnswerBroadcaster`（`push_views(targets)`、`all_sessions()`、`group_members_and_teachers(group)`、`teachers()`，沿用 `PhaseBroadcaster._send`，每個對象各自 `project()` 後送 `{"type":"view_updated","view":…}`）；修改 `backend/app/services/phase_manager.py` 的 `_transition`：在鎖內 `broadcast(notice)` 之後呼叫 `answer_broadcaster.push_views(all_sessions())`；`backend/app/state.py` 建立 `view_projector`、`answer_broadcaster`
- [ ] T014 [US1] 修改 `backend/app/api/ws.py` 的 `_snapshot` 加入 `"view": state.view_projector.project(session)`（老師保留 `groups`）；新增 `backend/app/api/routers/view.py` 的 `GET /api/view`（`get_current_session`，回 `{"view": …}`）並在 `backend/app/main.py` 掛載；執行 T009、T010、E2–E5 及全部既有測試至綠燈

**Checkpoint**：US1 後端完成；既有測試除 E1 外不受影響（E1 尚未修訂，因 publish-result 尚未實作，仍為 404）。

---

## Phase 4: User Story 2 — 以組別送出答案並得到順位（P1）

**Goal**：整題送出、不可修改、順位只由伺服器決定、同組只成功一次。

**Independent Test**：見 spec User Story 2；核心為 T016 的並發測試。

### Tests（先寫，確認紅燈）

- [ ] T015 [P] [US2] 撰寫 `backend/tests/unit/test_submission_service.py`（以 `set_question_count` 或匯入題組版範本建立題庫，直接呼叫 `SubmissionService.submit`）：
  - **各階段的階段檢查**：PREPARING → `ANSWERING_NOT_OPEN`；ENDED、RESULT_PUBLISHED → `ANSWERING_CLOSED`（每個階段各一個參數化案例，皆附 `phase`）；
  - **檢查順序**（research R2）：非搶答中＋內容空白 → 階段錯誤優先；題號不存在 → `QUESTION_NOT_FOUND`；已送出＋內容空白 → `ALREADY_SUBMITTED` 優先；格數不符 → `CELL_COUNT_MISMATCH`；
  - **整題拒絕且無部分資料**：題 1（2 格）只填第 1 格、第 2 格只有 `"  　\n"`、第 1 格 201 字（T002 案例）、兩格皆空、一格空一格過長（回 `INCOMPLETE_ANSWER` 且 `empty_cells`、`too_long_cells` 皆正確）——每個案例之後斷言 `SubmissionBook` 的內容、`submissions_of_group`、下一個序號與送出前完全相同；
  - 剛好 200 字（200 個家庭表情、199「中」＋`👍🏽`、前後空白＋200「中」）可送出；保存的答案為正規化後文字；
  - 接受後 `Submission` 不可變；`received_seq` 從 1 起全域遞增；同題 rank 依序 1、2、3
- [ ] T016 [P] [US2] 撰寫 `backend/tests/unit/test_submission_concurrency.py`（`pytest.mark.anyio`）：
  - **10 組同時送出同一題，重複 100 次**：每次建立全新 `AppState`、10 組各 1 名成員，以 `asyncio.gather` 同時 `submit`；斷言 rank 集合恰為 `{1..10}`、無重複、`received_seq` 嚴格遞增且與 rank 順序一致（SC-003）；
  - **同組 5 名成員同時送出同一題，重複 100 次**：恰 1 筆被接受、其餘 4 筆皆 `ALREADY_SUBMITTED`、保存的答案等於被接受那筆的內容（每名成員答案不同，SC-004）；
  - **送出與結束搶答同時**：以 `asyncio.gather` 交錯 20 筆送出與 1 次 `end_answering`，斷言被接受的提交 rank 連續無跳號、其餘皆 `ANSWERING_CLOSED`、結束後沒有新增提交；
  - 請求中夾帶的時間或順序不影響結果（服務介面不接受這些參數；API 層忽略多餘欄位由 T017 驗證）
- [ ] T017 [P] [US2] 撰寫 `backend/tests/api/test_answers_api.py`：contracts/http-api.md 錯誤表每一列的狀態碼、`code`、訊息原文與額外欄位（`emptyCells`、`tooLongCells`、`expected`、`phase`；「第 1、3 格尚未填寫」的串接格式）；老師呼叫 → 403 `STUDENT_ONLY`；無 token → 401；**組別在準備中被移除後，以該組成員的舊 token 送出 → 401 `UNAUTHENTICATED`**（spec Edge Cases「非成員送出」）；**含中文題號**：以 `FakeSheetsGateway.from_rows` 建立題號為「第1題」「第2題」的題庫，`POST /api/answers` 本體 `{"questionNumber": "第1題", …}` 送出成功，回應 view 的 `ownSubmissions[0].questionNumber == "第1題"`（research R11）；本體夾帶 `clientTime`、`rank`、`receivedSeq` 時被忽略且回應正常；成功回應 `{accepted: true, view}` 的 view 含本組 `ownSubmissions`、不含任何 `rank`
- [ ] T018 [P] [US2] 撰寫 `backend/tests/ws/test_submission_push.py`：Group1 兩名成員、Group2 一名、兩個老師連線；Group1 送出後 Group1 兩名成員都收到含題 1 `ownSubmissions` 的 `view_updated`（2 秒內），兩個老師都收到 `view_updated`；被拒絕的送出不產生任何推送（之後送 `ping` 下一則即 `pong`）
- [ ] T019 [US2] 執行 T015–T018 確認紅燈

### Implementation

- [ ] T020 [US2] 實作 `backend/app/services/submission_book.py`：`SubmissionBook`（`find`、`submissions_of`（依 rank）、`submissions_of_group`（依題目順序）、`add` 單一指派）與 `RankingService.assign(number) -> (received_seq, rank)`（`next_seq` 初始 1；rank = 該題已接受數 + 1；docstring 註明只能在持有 `activity_lock` 時呼叫）；`AppState` 新增 `submission_book`
- [ ] T021 [US2] 實作 `backend/app/services/submission_service.py` 的 `SubmissionService.submit(member, number, texts)`：一次 `async with state.activity_lock` 內依 research R2 的 8 個步驟執行，步驟 1–7 之間不得有 `await`；不合格時拋 `SubmitRejection(code, empty_cells, too_long_cells)`；接受後呼叫 `answer_broadcaster.push_views(group_members_and_teachers(group))`（鎖內）
- [ ] T022 [US2] 新增 `backend/app/api/routers/answers.py` 的 `POST /api/answers`（`require_student`；請求模型只有 `questionNumber: str`、`answers: list[str]`，`extra="ignore"`）、`backend/app/api/schemas.py` 的請求／回應模型，把 `SubmitRejection` 轉成 contracts 的錯誤格式；`ViewProjector` 學生 ANSWERING 加入本組 `ownSubmissions`（無 rank、無 submittedBy）；在 `backend/app/main.py` 掛載；執行 T015–T018 與全部既有測試至綠燈

**Checkpoint**：US2 後端完成；並發測試 100 次重複皆通過。

---

## Phase 5: User Story 3 — 搶答中的資訊隔離（P1）

**Goal**：學生在任何通道都只拿到本組資訊；搶答中沒有任何順位；已結束連本組答案也沒有。

**Independent Test**：以帶標記的答案（`SECRET-<組>-<題>`）跑完準備中、搶答中、已結束三個階段，掃描每個學生在三種通道收到的所有 JSON。老師端與「結果已公布」的隔離矩陣依賴階段 2 的投影，放在 T038。

### Tests（先寫，確認紅燈）

- [ ] T023 [P] [US3] 在 `backend/tests/unit/test_view_projector.py` 新增**學生 × 階段**參數化矩陣（學生 × PREPARING、ANSWERING、ENDED；老師端與 RESULT_PUBLISHED 於 T038 擴充）：準備資料為 Group1、Group2、Group3 分別送出含 `SECRET-<組>-Q<題>` 標記的答案；對學生 view 的 JSON 斷言 contracts/view-projection.md「學生投影永遠不含」表的每一格（禁止的鍵名以遞迴掃描所有 dict 鍵，禁止的他組標記以字串搜尋）；ENDED 的學生 view **完全等於** `{"role","phase","group","awaitingConfirmation"}`；這三個階段的學生 view 都不含 `submittedBy`、`receivedSeq`
- [ ] T024 [P] [US3] 撰寫 `backend/tests/api/test_view_isolation_http.py`：準備中、搶答中、已結束三個階段 × 三組學生，`GET /api/view` 的回應通過與 T023 相同的掃描；`POST /api/answers` 成功與失敗回應同樣通過掃描；學生呼叫 `POST /api/results/decisions` 與 `publish-result` 回 403（端點於 T036 實作前先標記 `xfail(strict=True)`，實作後移除）
- [ ] T025 [P] [US3] 撰寫 `backend/tests/ws/test_view_isolation_ws.py`：Group1、Group2、Group3 各 1 名成員與 1 個老師連線；**Group2 送出時，Group1 與 Group3 的連線完全收不到訊息**（各自送 `ping` 後下一則必為 `pong`）；開啟搶答與結束搶答後每個學生收到的 `view_updated` 通過掃描；已結束的 `view_updated` 不含任何答案（只檢查學生連線；老師連線的內容於 T038 檢查）
- [ ] T026 [P] [US3] 撰寫 `backend/tests/ws/test_view_isolation_reconnect.py`：準備中、搶答中、已結束三個階段各自讓學生斷線後以同一 token 重新 `auth`，以及以組別代碼重新加入的新成員，第一則 `snapshot.view` 通過掃描且等於同一 session 的 `GET /api/view`
- [ ] T027 [US3] 執行 T023–T026 確認紅燈（或確認失敗原因），修正 `backend/app/services/view_projector.py` 直到全部綠燈（不得以修改測試掃描規則的方式通過）

## ✋ 檢查點 1（階段 1 結束）

- `cd backend; uv run pytest` 全部通過；E2–E5 以外的既有測試未修改。
- 送出、順位、並發、學生端隔離（準備中／搶答中／已結束）的後端行為可用 `curl` 或 pytest 獨立檢查；可在此停下來審查。
- 尚未涵蓋：老師端投影與「結果已公布」的隔離（T038，階段 2）。

---

# 階段 2：老師檢視、結果確認與公布（後端）

## Phase 6: User Story 4 — 老師即時檢視作答狀況（P1）

**Goal**：老師看到每題 × 每組的送出狀態、答案、順位，隨送出即時更新。

**Independent Test**：兩個老師連線，三組依序送出，兩個老師都在 2 秒內收到更新且順位正確。

- [ ] T028 [P] [US4] 在 `backend/tests/unit/test_view_projector.py` 與新檔 `backend/tests/ws/test_teacher_board.py` 撰寫：老師 ANSWERING view 的 `groups` 含所有組別（含成員數 0 的組，依組別清單順序）、`board` 依題目順序、每題 `submissions` 依 rank 排列且含 `group`、`rank`、`answers`、敘述；兩個老師分頁在每次送出後 2 秒內收到相同的 `view_updated`（SC-007）；老師重新 `auth` 的 `snapshot.view` 與 `GET /api/view` 相同；先確認紅燈
- [ ] T029 [US4] 在 `backend/app/services/view_projector.py` 實作老師 ANSWERING／ENDED 的 `groups`、`board`（不含 `submittedBy`、`receivedSeq`），使 T028 綠燈

---

## Phase 7: User Story 5 — 老師確認結果並公布（P1）

**Goal**：結束搶答建立預設判定；已結束時改選或標記（後到者生效）；公布以最新判定為準並鎖定。

**Independent Test**：見 spec User Story 5。

### Tests（先寫，確認紅燈）

- [ ] T030 [P] [US5] 撰寫 `backend/tests/unit/test_result_decisions.py`（`pytest.mark.anyio`）：
  - **預設判定**：結束搶答後有提交的題目為 rank 1 的組、`is_default=True`；沒有提交的題目為 `NO_CORRECT`；
  - **判定改選與標記的階段限制**：PREPARING、ANSWERING、RESULT_PUBLISHED 呼叫 `set_decision` 皆 `DECISION_LOCKED`（附 `phase`），判定不變；
  - 選擇未送出的組 → `GROUP_NOT_SUBMITTED`；沒有提交的題目選 `WINNER` → `GROUP_NOT_SUBMITTED`、選 `NO_CORRECT` → 允許（`changed=False`）；題號不存在 → `QUESTION_NOT_FOUND`；與目前相同 → `changed=False` 且不推送；
  - **順位不受判定影響（FR-016）**：記下題 1 所有提交的 `(group, rank, received_seq)`，依序改選為 rank 2、rank 3 的組、標記 `NO_CORRECT`、再改回 rank 1 的組，每一步之後斷言該題所有提交的 `rank` 與 `received_seq` 與改選前完全相同；
  - **兩個老師分頁後到的生效**：以 `asyncio.gather` 先後送出「題 1 → Group2」與「題 1 → Group3」，最終判定等於後取得鎖的那一筆；重複 100 次，最終值永遠等於最後一個完成的請求，且每次套用後都有推送；
  - **公布時採用最新判定**：改選後立即公布，`confirmed_results()` 與學生的公布結果 view 都反映最後一次改選；以 `asyncio.gather` 交錯改選與公布：公布前套用的改選被納入，公布後的改選回 `DECISION_LOCKED`；
  - **公布後鎖定**：公布後 `set_decision` 回 `DECISION_LOCKED`；直接呼叫 `ResultDecisionBook.set()` 也拒絕（第二道保護）；兩次 `publish` 同時呼叫只轉換一次、另一次 `INVALID_TRANSITION`；
  - `confirmed_results()` 在公布前回空清單；公布後每題含判定與勝出組各格答案（`NO_CORRECT` 為 `None`）
- [ ] T031 [P] [US5] 撰寫 `backend/tests/api/test_results_api.py`：`POST /api/results/decisions` 與 `POST /api/activity/phase/publish-result` 依 contracts/http-api.md 的狀態碼、`code`、訊息原文、`changed` 欄位；學生呼叫回 403 `FORBIDDEN`；本體 `kind` 不合法回 422 `VALIDATION_ERROR`
- [ ] T032 [P] [US5] 撰寫 `backend/tests/ws/test_result_push.py`：結束搶答後所有學生收到 `awaitingConfirmation` 的 view、老師收到含 `decisions` 的 view；判定變更只推送給老師（學生送 `ping` 下一則即 `pong`）；**計時斷言**：兩個老師分頁連線，從送出 `POST /api/results/decisions` 起算，兩個分頁都在 2 秒內收到含新判定的 `view_updated`（SC-007）；公布後所有連線 2 秒內收到 `results`（每題敘述、判定、各組答案與 rank）
- [ ] T033 [US5] 依修訂清單完成 **E1**（`backend/tests/api/test_activity.py`），加註 `# 由 004 修訂`；執行 T030–T033 確認紅燈

### Implementation

- [ ] T034 [US5] 實作 `backend/app/services/result_confirmation.py`：`ResultDecisionBook`（`init_defaults`、`get`、`set`（`_locked` 時拋 `DECISION_LOCKED`）、`lock`、`all`）與 `ResultConfirmationService`（`set_decision(number, kind, group)` 在 `activity_lock` 內依 research R8 檢查並推送給全部老師；`publish()` 呼叫 `phase_manager.publish_result()`；`confirmed_results()`）；`AppState` 新增 `decision_book`、`result_service`
- [ ] T035 [US5] 修改 `backend/app/services/phase_manager.py` 的 `_transition`：在鎖內、轉換之後、廣播之前呼叫轉換後掛鉤——進入 ENDED → `decision_book.init_defaults(題目, submission_book)`；進入 RESULT_PUBLISHED → `decision_book.lock()`；轉換表 `TRANSITIONS` 不修改
- [ ] T036 [US5] 新增 `backend/app/api/routers/results.py` 的 `POST /api/results/decisions`（`require_teacher`）與 `backend/app/api/routers/activity.py` 的 `POST /api/activity/phase/publish-result`（`require_teacher`，回 `PhaseChangeResponse`，移除「預留」註解）；在 `backend/app/main.py` 掛載；移除 T024 的 `xfail`
- [ ] T037 [US5] 在 `backend/app/services/view_projector.py` 實作老師 ENDED 的 `decisions`、學生與老師 RESULT_PUBLISHED 的 `results`（每題 `question`、`decision`、依 rank 的 `submissions`）；執行 T030–T033、T023–T026 與全部既有測試至綠燈
- [ ] T038 [US3] **擴充隔離矩陣到老師端與「結果已公布」**（依賴 T029、T037）：在 `backend/tests/unit/test_view_projector.py`、`backend/tests/api/test_view_isolation_http.py`、`backend/tests/ws/test_view_isolation_ws.py`、`backend/tests/ws/test_view_isolation_reconnect.py` 新增參數化案例——(1) 學生 × RESULT_PUBLISHED：通過 contracts/view-projection.md「學生投影永遠不含」表的「結果已公布」列（不含 `receivedSeq`、`submittedBy`、`cell`、`sheetName`、`spreadsheetId`），且 `results` 含各組答案與 rank；(2) 老師 × 四個階段：符合該階段的老師 view 結構，任何階段都不含 `submittedBy`、`receivedSeq`；(3) 公布後每個學生與老師連線收到的 `view_updated`、重新 `auth` 的 `snapshot.view`、`GET /api/view` 三者相同且通過掃描；先確認紅燈，必要時修正 `backend/app/services/view_projector.py` 至綠燈（不得放寬掃描規則）

---

## Phase 8: User Story 6 — 重新整理與目前階段一致（P2）

- [ ] T039 [P] [US6] 撰寫 `backend/tests/api/test_refresh_consistency.py`：四個階段中，學生重新加入與老師重新登入後的 `snapshot.view` 與 `GET /api/view` 相同，且內容符合 contracts/view-projection.md 該階段的結構（準備中無題目、搶答中含本組已送出題目、已結束只有 `awaitingConfirmation`、公布後含 `results`）；若失敗則修正 `view_projector.py`

## ✋ 檢查點 2（階段 2 結束）

- `cd backend; uv run pytest` 全部通過；E1–E5 以外的既有測試未修改。
- 後端 US1–US6 全部完成，可只用 API 與 WebSocket 測試完整流程；可在此停下來審查。

---

# 階段 3：前端與收尾

## Phase 9: 前端基礎

- [ ] T040 [P] 撰寫 `frontend/src/shared/text/graphemeLength.test.ts`：以 `node:fs` 讀取 `backend/tests/fixtures/grapheme_cases.json`（與後端**同一份**案例，含 `repeat` 長字串），斷言 `graphemeLength(text) === expected`；確認紅燈
- [ ] T041 [P] 實作 `frontend/src/shared/text/graphemeLength.ts`（`Intl.Segmenter(undefined, { granularity: "grapheme" })`，不新增套件），使 T040 綠燈
- [ ] T042 修改 `frontend/src/api/types.ts`（`View`、`StudentView`、`TeacherView`、`QuestionView`、`SubmissionView`、`DecisionView` 依 contracts/view-projection.md；`snapshot.view?`、`view_updated`）、`frontend/src/session/SessionProvider.tsx`（`view` 狀態與 `setView`）、`frontend/src/sync/PhaseSyncClient.ts`（`snapshot.view` 與 `view_updated` 交給 `setView`；沒有 `view` 時為 `null`）；在**新檔** `frontend/src/sync/viewSync.test.ts` 測試兩種訊息的分派（不修改既有 `PhaseSyncClient.test.ts`）
- [ ] T043 [P] 把子功能 2 補充的敘述顯示抽成共用元件 `frontend/src/shared/components/QuestionCellDescription.tsx`（沿用 `QuestionImportPanel.tsx` 既有的 `<p className="question-description" style={{ whiteSpace: "pre-wrap" }}>`、`NO_DESCRIPTION`「（無題目敘述）」、`TRUNCATED_NOTICE`），並讓 `QuestionImportPanel.tsx` 改用它；DOM 輸出不得改變，子功能 2 補充的既有測試一行不改且全部通過

## Phase 10: 前端各 User Story（先寫測試，確認紅燈）

- [ ] T044 [P] [US1] 撰寫 `frontend/src/features/student-activity/StudentQuestions.test.tsx`：PREPARING 只顯示組別與階段、沒有題目；ANSWERING 依 view 列出題號、「第 1 格」「第 2 格」與敘述；敘述含 `<script>alert(1)</script>`、`<b>粗</b>`、`**Markdown**`、`https://example.com` 與換行時原樣顯示（`textContent` 相等、沒有 `<b>`／`<a>`／`<script>` 元素）；空敘述顯示「（無題目敘述）」；已截斷顯示截斷標示
- [ ] T045 [P] [US2] 撰寫 `frontend/src/features/student-activity/AnsweringView.test.tsx`：題 1 兩格都填才送出，請求本體為 `{questionNumber: "1", answers: [兩格]}`（**整題一次送出**）；有空白格時不送出並標示哪幾格未填；字數提示「n／200」以 `graphemeLength` 計算（貼入家庭表情顯示 1／200）、201 字顯示超過提示並停用送出；伺服器回 `ANSWER_TOO_LONG`／`INCOMPLETE_ANSWER` 時標出對應格、回 `ALREADY_SUBMITTED` 時顯示訊息；收到含 `ownSubmissions` 的 view 後該題顯示「本組已送出」、答案以純文字顯示且不可編輯；草稿不寫入 localStorage／sessionStorage／Cookie
- [ ] T046 [P] [US4] 撰寫 `frontend/src/features/answer-board/AnswerBoard.test.tsx`：每題列出敘述與所有組別（含未送出）；已送出的組顯示答案與順位、依順位排列；收到新的 view 後更新；答案以純文字顯示
- [ ] T047 [P] [US5] 撰寫 `frontend/src/features/answer-board/ResultConfirmationPanel.test.tsx`：ENDED 顯示每題目前判定（預設標示）；選擇其他組時先顯示 `role="dialog"` 確認提示（題號、原判定 → 新判定），取消不送請求、確認才送；「無人答對」同樣需確認；沒有提交的題目只能是「無人答對」；選擇與目前相同的判定不跳出提示；「公布結果」先顯示「公布後不可再改選」確認；伺服器回 `DECISION_LOCKED`／`INVALID_TRANSITION` 時顯示訊息
- [ ] T048 [P] [US5] 撰寫 `frontend/src/shared/components/PublishedResults.test.tsx` 與 `frontend/src/features/student-activity/AwaitingConfirmation.test.tsx`：學生 ENDED 只顯示「老師確認中」、不顯示任何答案；公布結果每題顯示敘述、勝出組或「無人答對」、各組答案與順位（學生與老師共用元件），全部純文字
- [ ] T049 [P] 撰寫 `frontend/src/features/answer-board/noUnsafeHtmlAnswering.test.ts`：以 `?raw` 讀取本功能所有新元件原始碼，斷言不含 `dangerouslySetInnerHTML` 與 `innerHTML`（不修改子功能 2 補充的 `noUnsafeHtml.test.ts`）
- [ ] T050 執行 T044–T049 確認紅燈

## Phase 11: 前端實作

- [ ] T051 [US1] 實作 `frontend/src/features/student-activity/StudentActivityPage.tsx` 依 `view.phase` 切換畫面，題目以 `QuestionCellDescription` 顯示，使 T044 綠燈；**必須保留子功能 1 的畫面約定，使既有 `StudentActivityPage.test.tsx` 一行不改即通過**：準備中仍顯示提示文字「等待老師開啟搶答」、保留 `data-testid="student-group"` 與 `PhaseBadge` 的 `data-testid="phase-badge"`；`view` 為 `null`（尚未收到 `snapshot.view`）時收到 `phase_changed` 仍正常顯示新階段，不拋錯（經檢查可達成，不需列為 E6）
- [ ] T052 [US2] 實作 `frontend/src/features/student-activity/AnsweringView.tsx` 與 `frontend/src/api/http.ts` 的 `submitAnswers()`，使 T045 綠燈
- [ ] T053 [US4] 實作 `frontend/src/features/answer-board/AnswerBoard.tsx` 並放入 `frontend/src/features/teacher-console/TeacherConsole.tsx`（搶答中以後顯示），使 T046 綠燈
- [ ] T054 [US5] 實作 `frontend/src/features/answer-board/ResultConfirmationPanel.tsx`（判定選擇、確認對話框沿用 `GroupPanel` 的 `role="dialog"` 做法、公布結果）、`frontend/src/shared/components/PublishedResults.tsx`、`frontend/src/features/student-activity/AwaitingConfirmation.tsx`，使 T047–T049 綠燈；執行 `npm test` 與 `npm run build` 全部通過

---

## Phase 12: Polish & 收尾

- [ ] T055 回歸檢查：執行後端、前端全部測試與 `npm run build`，在 `regression-baseline.md` 記錄完成後的數量與新增測試檔；逐檔比對既有測試數量不減少；
  - **測試檔比對**：執行 `git diff --name-status main -- backend/tests "frontend/src/**/*.test.*"`，確認被修改（`M`）的既有測試檔只有 E1–E5 所列的 5 個檔案；再以 `git diff main -- <該檔>` 對照 T001「E1–E5 修訂前紀錄」逐一確認：修改只在所列測試內、E1 的改名與新斷言與清單相同、E2–E5 仍為完全相等或更嚴格的斷言；
  - **元件檔另外比對**：執行 `git diff --name-status main -- frontend/src ":(exclude)frontend/src/**/*.test.*"`，確認被修改的既有元件只有 tasks 中列出的檔案（`QuestionImportPanel.tsx`（T043，DOM 不變）、`StudentActivityPage.tsx`、`TeacherConsole.tsx`、`types.ts`、`http.ts`、`SessionProvider.tsx`、`PhaseSyncClient.ts`），其餘為新增（`A`）；
  - 子功能 2 補充的 `QuestionImportPanel` 相關測試與 `StudentActivityPage.test.tsx` 一行未改
- [ ] T056 [P] 收尾圖表：在 `diagrams/sf2-class.puml` 的 `hide empty members` 之後加入 `scale max 4000 width`（附註解說明避免超過 PlantUML 4096 px 上限被裁切），執行 `java -jar plantuml.jar "./diagrams/*.puml"` 重新產圖，確認 `sf2-class.png` 寬度不超過 4096 px 且右側完整
- [ ] T057 [P] 機敏資料與儲存檢查：`test_no_secrets_leak.py`、`noBrowserStorage.test.tsx`、`test_no_cookies.py` 未修改且通過；以 `git grep` 確認新程式與文件沒有金鑰、`private_key` 或真實 token
- [ ] T058 [P] 建立 `specs/004-answering-and-results/manual-verification.md`：複製 quickstart.md §3 的 H1–H16 表格（欄位：操作、預期結果、實際結果、計時（秒）、通過、執行者／日期），以及表格前的「執行紀錄」欄位：開始時間、結束時間、總耗時（須在 15 分鐘內，SC-010）、執行者是否熟悉本系統（是／否；SC-010 要求不熟悉系統的同學執行）；**只留模板，所有結果欄位空白**；檔首註明「此任務完成且全部通過前，不可合併子功能 3＋4 的 PR」
- [ ] T059 【由人執行，不可由 AI 填寫】依 `manual-verification.md` 以真實 Google 試算表與多個瀏覽器分頁逐步執行 H1–H16，填寫實際結果、計時、通過與執行者／日期，以及開始／結束時間、總耗時（須在 15 分鐘內，SC-010）與執行者是否熟悉系統；**完成且全部通過前不可合併 PR**
- [ ] T060 圖表與程式碼一致性驗證（constitution 原則 VIII，最後執行）：依 quickstart.md §4 逐項比對 `diagrams/sf34-class.puml`、`sf34-submit-sequence.puml`、`sf34-result-sequence.puml`、`system-component.puml` 與程式碼（類別與方法名稱、送出檢查順序、錯誤代碼、轉換後掛鉤、推送對象）；結果寫入 `specs/004-answering-and-results/diagram-consistency.md`；有差異則改程式或改圖並重新產生 PNG

## ✋ 檢查點 3（PR 前）

- 前後端測試與建置全部通過；E1–E5 以外的既有測試未修改；圖表一致；T059 由人完成後才可合併 PR。

---

## Dependencies & Execution Order

```text
T001 → Phase 2（T002–T008）→ US1（T009–T014）→ US2（T015–T022）→ US3（T023–T027）→ ✋1
     → US4（T028–T029）→ US5（T030–T037）→ US3 擴充（T038）→ US6（T039）→ ✋2
     → 前端基礎（T040–T043）→ 前端測試（T044–T050）→ 前端實作（T051–T054）
     → 收尾（T055–T059）→ T060（最後）→ ✋3
```

- US2 依賴 US1 的 `ViewProjector` 與 `AnswerBroadcaster`；US3（T023–T027）依賴 US2 的提交資料；US4、US5 依賴 US2；US6 依賴 US5。
- T038 依賴 T029（老師端 `board`）與 T037（`decisions`、`results`），因此放在階段 2。
- 前端各 User Story 依賴對應的後端 story 與 T042。
- T059 必須在 T058 之後、PR 合併之前由人完成；T060 在所有實作完成後執行。

## Parallel Examples

- Phase 2：T002、T003、T004 可同時撰寫；T006、T007、T008 可同時實作。
- US2：T015、T016、T017、T018 分屬不同測試檔，可同時撰寫。
- US3：T023–T026 可同時撰寫。
- US5：T030、T031、T032 可同時撰寫。
- 前端：T044–T049 可同時撰寫；T040／T041 與 T043 可平行。
- 收尾：T056、T057、T058 可平行。

## Implementation Strategy

1. **MVP（檢查點 1）**：階段 1 完成即具備「題目下發 → 整題送出 → 伺服器順位 → 學生端資訊隔離」的完整後端，可用 API 測試驗證公平性核心。
2. **階段 2**：加入老師作答狀況、判定與公布，後端流程閉環，產生子功能 5 需要的 `confirmed_results()`。
3. **階段 3**：前端畫面、回歸、圖表收尾與人工驗證模板；人工驗證由人完成後才合併。
