# 回歸基準（T001）

在分支 `004-answering-and-results`、**尚未修改任何程式或測試**時建立（HEAD `3e8a61b`，工作目錄乾淨）。T055 以此比對：
既有測試數量不得減少，新增的測試另計。本文件不記錄任何金鑰或環境變數值。

## 基準結果

| 項目 | 指令 | 結果 |
|------|------|------|
| 後端測試 | `cd backend; uv run pytest -q` | **421 passed** |
| 前端測試 | `cd frontend; npm test` | **91 passed**（11 個測試檔） |
| 前端建置 | `cd frontend; npm run build` | 通過（含 `tsc` 型別檢查） |

## 基準：各測試檔的測試數量

後端（33 個檔，共 421）：

| 測試檔 | 數量 | 測試檔 | 數量 |
|--------|------|--------|------|
| `tests/api/test_activity.py` | 7 | `tests/unit/test_phase.py` | 7 |
| `tests/api/test_auth.py` | 8 | `tests/unit/test_phase_manager.py` | 6 |
| `tests/api/test_groups.py` | 7 | `tests/unit/test_question_descriptions.py` | 71 |
| `tests/api/test_import_errors.py` | 22 | `tests/unit/test_question_descriptions_performance.py` | 1 |
| `tests/api/test_key_not_configured.py` | 18 | `tests/unit/test_question_summary_descriptions.py` | 6 |
| `tests/api/test_no_cookies.py` | 2 | `tests/unit/test_service_account.py` | 13 |
| `tests/api/test_no_secrets_leak.py` | 3 | `tests/unit/test_session_registry.py` | 6 |
| `tests/api/test_question_descriptions_api.py` | 5 | `tests/unit/test_spreadsheet_model.py` | 52 |
| `tests/api/test_questions_api.py` | 9 | `tests/ws/test_kicked.py` | 2 |
| `tests/api/test_students_join.py` | 9 | `tests/ws/test_phase_broadcast.py` | 2 |
| `tests/unit/test_activity_lock_race.py` | 3 | `tests/ws/test_question_descriptions_ws.py` | 3 |
| `tests/unit/test_google_sheets_errors.py` | 27 | `tests/ws/test_questions_updated.py` | 3 |
| `tests/unit/test_group.py` | 4 | `tests/ws/test_student_channel.py` | 5 |
| `tests/unit/test_group_registry.py` | 12 | `tests/ws/test_teacher_snapshot.py` | 1 |
| `tests/unit/test_guided_notes_parser.py` | 80 | `tests/ws/test_ws_channel.py` | 5 |
| `tests/unit/test_import_in_progress_flag.py` | 7 | `tests/unit/test_import_service.py` | 5 |
| `tests/unit/test_import_vs_open_answering_race.py` | 10 | | |

前端（11 個檔，共 91）：

| 測試檔 | 數量 |
|--------|------|
| `src/features/question-import/QuestionImportPanel.test.tsx` | 35 |
| `src/features/question-import/QuestionDescriptions.test.tsx` | 19 |
| `src/features/teacher-console/GroupPanel.test.tsx` | 10 |
| `src/sync/PhaseSyncClient.test.ts` | 8 |
| `src/features/teacher-console/PhaseControls.test.tsx` | 5 |
| `src/features/student-join/StudentJoinPage.test.tsx` | 3 |
| `src/test/noBrowserStorage.test.tsx` | 3 |
| `src/features/question-import/noUnsafeHtml.test.ts` | 2 |
| `src/features/student-activity/StudentActivityPage.test.tsx` | 2 |
| `src/features/teacher-auth/TeacherLoginPage.test.tsx` | 2 |
| `src/session/kicked.test.tsx` | 2 |

## E1–E5 修訂前紀錄（供 T055 逐一比對）

| # | 檔案 | 原本的測試名稱 | 原斷言摘要 |
|---|------|----------------|------------|
| E1 | `backend/tests/api/test_activity.py` | `test_no_publish_result_endpoint` | 老師呼叫 `POST /api/activity/phase/publish-result` → `status_code == 404` |
| E2 | `backend/tests/ws/test_student_channel.py` | `test_student_snapshot_has_no_other_groups` | `ws.receive_json() == {"type": "snapshot", "role": "student", "phase": "PREPARING", "group": "Group4"}` |
| E3 | `backend/tests/ws/test_ws_channel.py` | `test_ping_pong_and_snapshot` | `snap == {"type": "snapshot", "role": "student", "phase": "PREPARING", "group": "Group2"}`，之後 `ping` → `{"type": "pong"}` |
| E4 | `backend/tests/ws/test_questions_updated.py` | `test_teacher_snapshot_is_unchanged_by_questions` | `set(snap) == {"type", "role", "phase", "groups"}` |
| E5 | `backend/tests/ws/test_phase_broadcast.py` | `test_broadcast_to_all_within_2_seconds` | 開啟搶答後每個連線讀 1 則 `phase_changed`（`phase == "ANSWERING"`，2 秒內）；結束搶答後每個連線讀 1 則，`["phase"] == "ENDED"` |

## 紅燈紀錄

每一組都在**尚未實作功能**時第一次執行。為了讓失敗原因是「功能未實作」而不是匯入錯誤，第一次執行若出現
`ModuleNotFoundError`，就先建立只含簽名、內容是 `raise NotImplementedError("T0xx")` 的暫時樁（實作時整份取代），再重跑記錄。

| 任務 | 測試群組 | 第一次執行（暫時樁之後）的結果 | 失敗原因 |
|------|----------|--------------------------------|----------|
| T005 | `test_text_length.py`、`test_answer_domain.py` | 45 failed、2 passed。（建立暫時樁之前：2 個檔案 `ModuleNotFoundError: app.domain.answer` 收集失敗） | `NotImplementedError: T006` ×25、`NotImplementedError: T007` ×14、`DID NOT RAISE FrozenInstanceError` ×3、`assert 0 == 200`（`MAX_ANSWER_LENGTH`）、`DecisionKind` 缺 `NO_CORRECT`；2 個通過的是「案例檔涵蓋契約」與「欄位順序」守門測試 |
| T011 | `test_view_projector.py`（US1 部分） | 14 failed | 全部 `NotImplementedError: T012` |
| T011 | `test_question_release.py` | 5 failed | 3 個「3.0 秒內沒有收到 WebSocket 訊息」（沒有 `view_updated`）、`KeyError: 'view'`（snapshot 沒有 view）、`GET /api/view` 回 404 |
| T011 | E2 `test_student_snapshot_has_no_other_groups`、E3 `test_ping_pong_and_snapshot`、E4 `test_teacher_snapshot_is_unchanged_by_questions` | 各 1 failed | `==` 比對：右側多了 `view`（snapshot 尚無 view） |
| T011 | E5 `test_broadcast_to_all_within_2_seconds` | **卡住**（以 shell `timeout 40` 終止，exit 124） | 第一則 `phase_changed` 之後等不到 `view_updated`。這是既有測試，只能用原本的 `receive_json()`（不加逾時），所以紅燈表現為卡住而非斷言失敗 |
| T019 | `test_submission_service.py` | 28 failed、1 passed | `NotImplementedError: T021`；通過的是「服務介面沒有時間或順位參數」守門測試 |
| T019 | `test_submission_concurrency.py` | 9 failed、1 passed | `NotImplementedError: T021`（各案例的 `gather` 結果也是 NotImplementedError）；通過的是介面守門測試 |
| T019 | `test_answers_api.py` | 25 failed | 全部 `404 Not Found`（`POST /api/answers` 路由不存在） |
| T019 | `test_submission_push.py` | 4 failed | `POST /api/answers` 回 404 |
| T027 | `test_view_projector.py` 學生 × 階段矩陣、`test_view_isolation_http.py`、`test_view_isolation_ws.py`、`test_view_isolation_reconnect.py` | **沒有紅燈**：62 passed、2 xfailed（strict） | 見下方說明 |

**T027 沒有紅燈的原因**：`ViewProjector` 在 T012、T022 就以白名單方式實作，隔離行為在這些測試寫好之前已經成立，所以新增的隔離測試一開始就是綠燈。
為了證明它們真的會抓到外洩，改以突變檢查 (d)（`ViewProjector` 在搶答中對學生多回傳他組作答）驗證：17 個測試轉紅，涵蓋單元、HTTP、WebSocket 重連、WebSocket 推送四條通道。
兩個 `xfail(strict=True)`（學生呼叫 `POST /api/results/decisions`、`publish-result`）依 T024 的規定留到 T036 才移除。

## 階段 1 完成後的結果（T001–T027）

| 項目 | 基準 | 階段 1 完成後 |
|------|------|----------------|
| 後端測試 | 421 passed | **603 passed、2 xfailed** |
| 既有測試的修訂 | — | 只有 E2、E3、E4、E5 四個檔案；E1 未動，`test_no_publish_result_endpoint` 仍通過（`publish-result` 仍是 404） |

## 階段 2 紅燈紀錄（T028–T039）

同階段 1 的做法：先建立只含 `raise NotImplementedError("T034")` 的暫時樁（`ResultDecisionBook`、`ResultConfirmationService`，並掛在 `AppState`），再第一次執行。

| 任務 | 測試群組 | 第一次執行的結果 | 失敗原因 |
|------|----------|------------------|----------|
| T028 | `test_view_projector.py`（老師作答狀況） | 5 failed（其餘 29 個既有／階段 1 測試通過） | `KeyError: 'groups'`、`KeyError: 'board'`、老師 ANSWERING view 鍵集合只有 `{role, phase}` |
| T028 | `test_teacher_board.py` | 2 failed、1 passed | `KeyError: 'board'`；通過的是「snapshot 保留 groups 成員數」守門測試 |
| T030 | `test_result_decisions.py` | 19 failed（全部） | `NotImplementedError: T034`（含 `'NotImplementedError' object has no attribute 'changed'`） |
| T031 | `test_results_api.py` | 26 failed（全部） | 全部 `404 Not Found`：兩個端點不存在 |
| T032 | `test_result_push.py` | 4 failed（全部） | `KeyError: 'decisions'`、`POST /api/results/decisions`、`publish-result` 回 404 |
| T033 | E1 `test_publish_result_requires_ended` | 1 failed | `assert 404 == 409`（端點尚不存在） |
| T038 | 隔離矩陣擴充（老師 × 四階段、學生 × 結果已公布） | **沒有紅燈** | 見下方說明 |
| T039 | `test_refresh_consistency.py` | **沒有紅燈**（11 passed） | 見下方說明 |

**T038、T039 沒有紅燈的原因**：這兩組測試寫在 T037 之後。`ViewProjector` 的老師與公布結果投影在 T029、T037 已經實作，所以測試一開始就是綠燈。
為證明它們會抓到外洩，做了突變 (j)：(j1) 老師準備中多回傳 `groups`／`board` → 6 個轉紅；(j1b) 老師搶答中多回傳 `decisions` → 6 個轉紅；
(j2) 學生已結束階段多回傳本組作答 → 25 個轉紅，涵蓋單元、HTTP、WebSocket 重連、WebSocket 推送四條通道。

## 階段 2 完成後的結果（T028–T039）

| 項目 | 階段 1 | 階段 2 完成後 |
|------|--------|----------------|
| 後端測試 | 603 passed、2 xfailed | **722 passed**（新增 119 個；兩個 `xfail(strict)` 已於 T036 移除並轉為一般測試） |
| 前端測試 | 91 passed | 91 passed（未動） |
| 既有測試的修訂 | E2–E5 | 另有 E1：`test_no_publish_result_endpoint` → `test_publish_result_requires_ended`（`# 由 004 修訂`）。E2–E5 的檔案相對階段 1 的 commit 沒有任何變動 |

## 階段 3 紅燈紀錄（T040–T054，前端）

先建立只含 `throw new Error("not implemented: T041")` 或 `return null` 的暫時樁（`graphemeLength`、`AnsweringView`、`AwaitingConfirmation`、`AnswerBoard`、`ResultConfirmationPanel`、`PublishedResults`），再第一次執行。

| 任務 | 測試檔 | 第一次執行 | 失敗原因 |
|------|--------|------------|----------|
| T040 | `graphemeLength.test.ts` | 19 failed／21 | `Error: not implemented: T041` |
| T042 | `viewSync.test.ts` | 7 failed／9 | `view` 狀態不存在：`expected { phase } to deeply equal { phase, view }` |
| T044 | `StudentQuestions.test.tsx` | 6 failed／8 | 找不到 `data-testid="question-1"`（尚未顯示題目） |
| T045 | `AnsweringView.test.tsx` | 15 failed／16 | 找不到 `題 1 第 1 格` 作答欄（暫時樁回傳 null） |
| T046 | `AnswerBoard.test.tsx` | 6 failed／7 | 找不到 `board-1`、`board-row-1-Group1` |
| T047 | `ResultConfirmationPanel.test.tsx` | 11 failed／12 | 找不到 `題 1 判定` 選單與「公布結果」按鈕 |
| T048 | `PublishedResults.test.tsx` | 8 failed／8 | 找不到 `result-1`、`decision-1` |
| T048 | `AwaitingConfirmation.test.tsx` | 4 failed／4 | 找不到「老師確認中」 |
| 合計 | | **76 failed** | 全部是功能未實作 |

**一開始就綠燈的兩組**：
- T043 `QuestionDescriptionDom.test.tsx`（2 個）：這是「抽出共用元件前後 DOM 必須相同」的守門測試，**刻意先以原本的實作寫成並通過**，抽出之後仍通過。
  以突變證明有效：拿掉共用元件的 `white-space: pre-wrap` → 這組與既有的 003 `QuestionDescriptions.test.tsx`、`StudentQuestions.test.tsx` 共 4 個轉紅。
- T049 `noUnsafeHtmlAnswering.test.ts`（17 個）：寫的時候暫時樁沒有任何被禁止的字串，所以綠燈。以突變證明有效：在 `AnswerBoard.tsx` 放入 `dangerouslySetInnerHTML` → 該組轉紅。

## 階段 3 完成後的結果（T040–T060）

| 項目 | 階段 2／基準 | 階段 3 完成後 |
|------|--------------|----------------|
| 後端測試 | 722 passed | **722 passed**（未動） |
| 前端測試 | 基準 91 passed（11 檔） | **195 passed**（21 檔；新增 104 個、新增 10 個測試檔；既有 91 個一行未改且全部通過） |
| 前端建置 | 通過 | 通過（`tsc --noEmit` ＋ `vite build`） |

前端新增測試檔：`graphemeLength.test.ts`（21）、`viewSync.test.ts`（9）、`QuestionDescriptionDom.test.tsx`（2）、`StudentQuestions.test.tsx`（8）、`AnsweringView.test.tsx`（16）、
`AnswerBoard.test.tsx`（7）、`ResultConfirmationPanel.test.tsx`（12）、`PublishedResults.test.tsx`（8）、`AwaitingConfirmation.test.tsx`（4）、`noUnsafeHtmlAnswering.test.ts`（17）。

### T055 既有測試檢查

`git diff --name-status main -- backend/tests "frontend/src/**/*.test.*" frontend/src/test`：被修改（`M`）的既有測試檔只有 **E1～E5 的 5 個檔案**
（`test_activity.py`、`test_student_channel.py`、`test_ws_channel.py`、`test_questions_updated.py`、`test_phase_broadcast.py`），其餘都是新增（`A`）；前端沒有任何既有測試檔被修改。
`test_no_secrets_leak.py`、`noBrowserStorage.test.tsx`、`test_no_cookies.py` 未修改且通過。

`git diff --name-status main -- frontend/src`（排除測試）被修改的既有元件：`QuestionImportPanel.tsx`（T043，DOM 不變）、`StudentActivityPage.tsx`、`TeacherConsole.tsx`、
`types.ts`、`http.ts`、`SessionProvider.tsx`、`PhaseSyncClient.ts`，與 tasks 列出的檔案相同，其餘都是新增。
