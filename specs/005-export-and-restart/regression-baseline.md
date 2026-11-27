# 回歸基準（T001）

在分支 `005-export-and-restart`、**尚未修改任何程式或測試**時建立（HEAD `21c6d7b`，工作目錄乾淨）。T044 以此比對：
既有測試數量不得減少，新增的測試另計。本文件不記錄任何金鑰、金鑰路徑或環境變數值。

## 基準結果

| 項目 | 指令 | 結果 |
|------|------|------|
| 後端測試 | `cd backend; uv run pytest -q` | **722 passed**（49 個測試檔） |
| 前端測試 | `cd frontend; npm test` | **195 passed**（21 個測試檔） |
| 前端建置 | `cd frontend; npm run build` | 通過（含 `tsc` 型別檢查） |

## 基準：各測試檔的測試數量

後端（49 個檔，共 722）：

| 測試檔 | 數量 | 測試檔 | 數量 |
|--------|------|--------|------|
| `tests/api/test_activity.py` | 7 | `tests/unit/test_phase_manager.py` | 6 |
| `tests/api/test_answers_api.py` | 25 | `tests/unit/test_question_descriptions.py` | 71 |
| `tests/api/test_auth.py` | 8 | `tests/unit/test_question_descriptions_performance.py` | 1 |
| `tests/api/test_groups.py` | 7 | `tests/unit/test_question_summary_descriptions.py` | 6 |
| `tests/api/test_import_errors.py` | 22 | `tests/unit/test_result_decisions.py` | 19 |
| `tests/api/test_key_not_configured.py` | 18 | `tests/unit/test_service_account.py` | 13 |
| `tests/api/test_no_cookies.py` | 2 | `tests/unit/test_session_registry.py` | 6 |
| `tests/api/test_no_secrets_leak.py` | 3 | `tests/unit/test_spreadsheet_model.py` | 52 |
| `tests/api/test_question_descriptions_api.py` | 5 | `tests/unit/test_submission_concurrency.py` | 10 |
| `tests/api/test_questions_api.py` | 9 | `tests/unit/test_submission_service.py` | 29 |
| `tests/api/test_refresh_consistency.py` | 11 | `tests/unit/test_text_length.py` | 26 |
| `tests/api/test_results_api.py` | 26 | `tests/unit/test_view_projector.py` | 55 |
| `tests/api/test_students_join.py` | 9 | `tests/ws/test_kicked.py` | 2 |
| `tests/api/test_view_isolation_http.py` | 31 | `tests/ws/test_phase_broadcast.py` | 2 |
| `tests/unit/test_activity_lock_race.py` | 3 | `tests/ws/test_question_descriptions_ws.py` | 3 |
| `tests/unit/test_answer_domain.py` | 21 | `tests/ws/test_question_release.py` | 5 |
| `tests/unit/test_google_sheets_errors.py` | 27 | `tests/ws/test_questions_updated.py` | 3 |
| `tests/unit/test_group.py` | 4 | `tests/ws/test_result_push.py` | 4 |
| `tests/unit/test_group_registry.py` | 12 | `tests/ws/test_student_channel.py` | 5 |
| `tests/unit/test_guided_notes_parser.py` | 80 | `tests/ws/test_submission_push.py` | 4 |
| `tests/unit/test_import_in_progress_flag.py` | 7 | `tests/ws/test_teacher_board.py` | 3 |
| `tests/unit/test_import_service.py` | 5 | `tests/ws/test_teacher_snapshot.py` | 1 |
| `tests/unit/test_import_vs_open_answering_race.py` | 10 | `tests/ws/test_view_isolation_reconnect.py` | 28 |
| `tests/unit/test_phase.py` | 7 | `tests/ws/test_view_isolation_ws.py` | 4 |
| | | `tests/ws/test_ws_channel.py` | 5 |

前端（21 個檔，共 195）：

| 測試檔 | 數量 | 測試檔 | 數量 |
|--------|------|--------|------|
| `src/features/answer-board/AnswerBoard.test.tsx` | 7 | `src/features/student-join/StudentJoinPage.test.tsx` | 3 |
| `src/features/answer-board/ResultConfirmationPanel.test.tsx` | 12 | `src/features/teacher-auth/TeacherLoginPage.test.tsx` | 2 |
| `src/features/answer-board/noUnsafeHtmlAnswering.test.ts` | 17 | `src/features/teacher-console/GroupPanel.test.tsx` | 10 |
| `src/features/question-import/QuestionDescriptionDom.test.tsx` | 2 | `src/features/teacher-console/PhaseControls.test.tsx` | 5 |
| `src/features/question-import/QuestionDescriptions.test.tsx` | 19 | `src/session/kicked.test.tsx` | 2 |
| `src/features/question-import/QuestionImportPanel.test.tsx` | 35 | `src/shared/components/PublishedResults.test.tsx` | 8 |
| `src/features/question-import/noUnsafeHtml.test.ts` | 2 | `src/shared/text/graphemeLength.test.ts` | 21 |
| `src/features/student-activity/AnsweringView.test.tsx` | 16 | `src/sync/PhaseSyncClient.test.ts` | 8 |
| `src/features/student-activity/AwaitingConfirmation.test.tsx` | 4 | `src/sync/viewSync.test.ts` | 9 |
| `src/features/student-activity/StudentActivityPage.test.tsx` | 2 | `src/test/noBrowserStorage.test.tsx` | 3 |
| `src/features/student-activity/StudentQuestions.test.tsx` | 8 | | |

## T1、T2 修訂前紀錄（供 T044 比對）

檔案：`backend/tests/unit/test_phase.py`（共 7 個測試；其餘 5 個不修改）。

| # | 原本的測試名稱 | 原斷言摘要 |
|---|----------------|------------|
| T1 | `test_only_three_transitions` | `set(TRANSITIONS) == {"open_answering", "end_answering", "publish_result"}`；轉換對 `{(t.source, t.target)}` `==` 恰為 `(PREPARING, ANSWERING)`、`(ANSWERING, ENDED)`、`(ENDED, RESULT_PUBLISHED)` 三組 |
| T2 | `test_result_published_is_terminal` | `assert not any(P.RESULT_PUBLISHED.can_transition_to(p) for p in P)`（「結果已公布」沒有任何出邊） |

不修改的其他測試：`test_open_answering_requires_questions_guard`、`test_preparing_cannot_jump_to_ended`、`test_ended_cannot_return_to_answering`、`test_valid_transitions_allowed`、`test_display_names`。

## 紅燈紀錄

先建立只含簽名或 `raise NotImplementedError("T005"／"T013")` 的暫時樁（`domain/export.py`、`export_state.py`、`restart.py`、各 `clear()`、`broadcast_questions_cleared`，並掛在 `AppState`），
再第一次執行，所以失敗原因是「功能未實作」而不是匯入錯誤。

| 任務 | 測試群組 | 第一次執行的結果 | 失敗原因 |
|------|----------|------------------|----------|
| T004 | `test_service_account_scopes.py`（T002） | **9 passed（本來就綠燈）** | 正向測試通過是預期的（`SCOPES` 本來就含讀寫範圍）；反向測試通過代表唯讀範圍被正確判為失敗。以 T002 反向突變證明測得到，見下方 |
| T004 | `test_clear_and_export_state.py`（T003） | 18 failed、3 passed（共 21） | `NotImplementedError: T005` ×6（各 `clear()`）、`DID NOT RAISE FrozenInstanceError` ×6（暫時樁不是 frozen）、`DID NOT RAISE ValueError`（不變式）、`WritebackStatus` 缺 `INTERRUPTED`、暫時樁 `ActivityExportState` 沒有 `csv_exported_at` 等屬性；通過的 3 個是「欄位順序」「ExportRow 可為空值」「WriteOutcomeUnknown 是例外」守門測試 |
| T011 | T1、T2（`test_phase.py`，T007） | 2 failed、5 passed | T1：`{3 個動作} == {5 個動作}`（轉換表尚無重新開始）；T2：`set() == {PREPARING}`（「結果已公布」尚無出邊） |
| T011 | `test_restart_service.py`（T008） | 16 failed（全部） | `NotImplementedError: T013` ×11；暫時樁 `export_state` 沒有 `csv_exported_at` 屬性 ×4（`AttributeError`）；`assert 0 == 1` ×1（rank 重新從 1） |
| T011 | `test_restart_api.py`（T009） | 15 failed（全部；之後為了加強組別檢查又新增 1 個，共 16） | 全部 `404 Not Found`：`POST /api/activity/phase/restart` 不存在 |
| T011 | `test_restart_push.py`（T010） | 7 failed（全部） | 重新開始端點 404；`3.0 秒內沒有收到 WebSocket 訊息`；`'RESULT_PUBLISHED' == 'PREPARING'` |

## 階段 1 完成後的結果（T001–T014）

| 項目 | 基準 | 階段 1 完成後 |
|------|------|----------------|
| 後端測試 | 722 passed | **791 passed**（新增 69 個，無任何新的紅燈） |
| 既有測試的修訂 | — | 只有 T1、T2（`backend/tests/unit/test_phase.py`），皆加註 `# 由 005 修訂`；其他 5 個測試一行未改 |
| 前端 | 195 passed | 未動（階段 1 只驗證後端） |

階段 1 新增的測試檔：`test_service_account_scopes.py`（9）、`test_clear_and_export_state.py`（21）、`test_restart_service.py`（16）、`test_restart_api.py`（16）、`test_restart_push.py`（7）。

## 階段 2 紅燈紀錄（T015–T031）

CSV 與寫回服務先建立只含 `raise NotImplementedError("T018"／"T028")` 的暫時樁。`FakeSheetsGateway`（測試替身）與真實 `GoogleSheetsGateway` 的新方法在 T026／T027 才實作，
所以 T020、T021、T027 的紅燈是「缺少該方法或參數」（`AttributeError`、`TypeError: unexpected keyword argument`），不是匯入錯誤。

| 任務 | 測試群組 | 第一次執行的結果 | 失敗原因 |
|------|----------|------------------|----------|
| T017 | `test_csv_export.py` | 45 failed（全部） | `NotImplementedError: T018` |
| T017 | `test_export_api.py`（階段 2 開始時 13 個） | 13 failed（全部） | 端點不存在（404） |
| T025 | `test_fake_sheets_gateway_write.py` | 30 failed、1 passed | 替身尚無 `write_values`、版面輔助與失敗模式參數（`AttributeError`、`TypeError`）；通過的是「預設行為不變」守門測試 |
| T025 | `test_writeback_layout.py` | 12 failed（全部） | 替身缺 `set_cell`、`insert_rows`、`delete_rows`、`delete_sheet` |
| T025 | `test_writeback_service.py` | 30 failed（全部） | `NotImplementedError: T028` |
| T025 | `test_writeback_locking.py` | 13 failed（全部） | `NotImplementedError: T028`、替身缺 `write_started` |
| T025 | `test_writeback_api.py`（階段 2 開始時 26 個） | 22 failed、4 passed | 端點不存在（404）；通過的是「學生 view 沒有 export」等守門測試 |
| T025 | `test_writeback_push.py` | 4 failed、3 passed | 端點 404、替身缺 `write_started`；通過的是學生端守門測試 |
| T025 | `test_export_formats.py`（T030） | 3 failed、3 passed | 寫回端點 404；**CSV 部分一開始就綠燈**，因為 T018、T019 已先完成 |
| T027 | `test_google_sheets_write.py` | 27 failed（全部） | `GoogleSheetsGateway` 沒有 `write_values` |

**一開始就綠燈的測試**：T030 的 3 個 CSV 測試（原因：CSV 已在 T018、T019 實作）、`test_fake_sheets_gateway_write.py` 的預設行為守門測試、各 API 與 WebSocket 檔裡的「學生沒有 export」守門測試。
這些由突變檢查證明有效：`test_csv_export.py` 與 `test_export_api.py` 對 CSV 的 7 個防注入開頭字元各自轉紅；學生沒有 `export` 的守門測試則靠 `ViewProjector` 本身只對老師 view 加區塊（學生 view 的程式碼沒有任何改動）。

## 階段 3 完成後的結果（T032–T048；T047 人工驗證尚未執行）

| 項目 | 基準 | 階段 3 完成後 |
|------|------|----------------|
| 後端測試 | 722 passed | **1003 passed**（與階段 2 相同；階段 3 未改後端程式） |
| 前端測試 | 195 passed（21 檔） | **267 passed（30 檔）**，新增 72 個、9 個新檔，既有前端測試一行未改 |
| 前端建置 | 通過 | 通過（`tsc` ＋ `vite build`） |
| 後端被修改的既有測試檔 | — | 只有 `test_phase.py`（T1、T2）與測試替身 `fake_sheets_gateway.py`（參數只增不改） |

前端新增測試檔：`questionsCleared.test.ts`、`RestartButton.test.tsx`、`StudentAfterRestart.test.tsx`、`downloadFilename.test.ts`、`ExportCsvButton.test.tsx`、`WritebackPanel.test.tsx`、
`noUnsafeHtmlExport.test.ts`、`studentNoExport.test.tsx`、`ResultsExportPanel.test.tsx`；共用工具 `src/test/exportFixtures.ts`。

階段 3 紅燈：6 個新測試檔因元件模組不存在而失敗（匯入錯誤，這是前端「先寫測試」的自然紅燈）；
`questionsCleared`（2）、`StudentAfterRestart`（3）、`studentNoExport`（5）一開始就綠燈，原因是既有執行期行為已符合，改以突變 (r)、(x)、(u) 證明測得到。

依賴 `FakeSheetsGateway` 的既有後端測試檔，每檔測試數量與 T001 基準相同（`--collect-only` 逐檔比對）。

## 階段 2 完成後的結果（T015–T031）

| 項目 | 階段 1 | 階段 2 完成後 |
|------|--------|----------------|
| 後端測試 | 791 passed | **1003 passed**（新增 212 個，無任何新的紅燈） |
| 既有測試檔 | — | 一行未改；被修改的測試相關檔只有測試替身 `tests/fakes/fake_sheets_gateway.py`（參數只增不改） |
| 子功能 2、2 補充既有測試 | — | 每個檔的測試數量與 T001 基準完全相同，全部通過（見 T044 表） |

階段 2 新增的測試檔：`test_csv_export.py`（45）、`test_export_api.py`（14）、`test_fake_sheets_gateway_write.py`（31）、`test_google_sheets_write.py`（27）、
`test_writeback_layout.py`（12）、`test_writeback_service.py`（30）、`test_writeback_locking.py`（13）、`test_writeback_api.py`（27）、`test_writeback_push.py`（7）、`test_export_formats.py`（6）。
另有共用工具 `tests/writeback_helpers.py`。

依賴 `FakeSheetsGateway` 或 `fake_gateway` 的既有測試檔（`git grep -l "FakeSheetsGateway\|fake_gateway" backend/tests`），數量與 T001 基準相同：
`test_import_errors.py`（22）、`test_no_secrets_leak.py`（3）、`test_question_descriptions_api.py`（5）、`test_guided_notes_parser.py`（80）、`test_import_in_progress_flag.py`（7）、
`test_import_service.py`（5）、`test_import_vs_open_answering_race.py`（10）、`test_question_descriptions.py`（71）、`test_question_descriptions_performance.py`（1）、
`test_spreadsheet_model.py`（52）、`test_questions_updated.py`（3），以及由 conftest 的自動替身間接依賴的 `test_questions_api.py`（9）等。

## Phase 7 完成後的結果（T049–T055，人工驗證 M5 發現的作答格定位修訂）

| 項目 | 修訂前 | 修訂後 |
|------|--------|--------|
| 後端測試 | 1003 passed | **1052 passed**（新增 49 個、2 個新檔：`test_answer_cell_range.py`（43）、`test_writeback_answer_range.py`（6）） |
| 前端測試 | 267 passed（30 檔） | 267 passed（30 檔），一行未改 |

新增測試先寫並確認紅燈：49 個中 29 個失敗（`answer_end_column` 不存在或作答格仍是標號格）；20 個一開始就綠燈，是「行為不變」的守門測試
（非標號格式、單欄、表頭沒合併、合併左上角、單題版、格式變化版寫回等），以突變 (1)、(2)、(5)、(6) 證明測得到。

**既有後端測試修訂（只改題組範本題 1、2 的位置斷言，全部加註 `# 由 005 修訂`，沒有放寬、刪除或 skip）：**

| 檔案 | 修訂 |
|------|------|
| `tests/unit/test_guided_notes_parser.py` | `GROUP_EXPECTED`：題 1、2 → `H5/H6`、`H8/H9`（`test_question_descriptions.py` 共用此常數） |
| `tests/unit/test_question_descriptions.py` | `GROUP_LITERALS` 的鍵 `G5/G6` → `H5/H6`（敘述文字不變） |
| `tests/unit/test_import_service.py` | 題 2 作答格 `G8、G9` → `H8、H9` |
| `tests/unit/test_import_vs_open_answering_race.py` | 反向匯入後題 2 作答格 `G8、G9` → `H8、H9` |
| `tests/unit/test_question_summary_descriptions.py` | 摘要的題 1、2 作答格 → `H5/H6`、`H8/H9` |
| `tests/api/test_questions_api.py` | 匯入回應的題 1、2 作答格與 detail 的 `cell` → `H` 欄 |
| `tests/api/test_writeback_api.py` | `SAMPLE_CELLS` 與 `G5` → `H5` |
| `tests/api/test_export_formats.py` | 題組版寫回的 writes 清單與 `G5/G6` → `H5/H6`；另加標號 `G5`＝`（1）`、`G6`＝`（2）` 保留的斷言（更嚴格） |
| `tests/ws/test_question_descriptions_ws.py` | 摘要與 import-status 的 `G5/G6` → `H5/H6`；學生不得收到的清單新增 `學習單!H5`（保留原 `G5`） |

其餘既有測試（含 `test_phase.py` 的 T1、T2、前端 267 個）本階段未改。
修訂前逐檔確認：以上位置斷言中，`GROUP_EXPECTED` 與 `GROUP_LITERALS` 是由範本讀出的預期值常數（其他檔案共用），其餘為字面值。

## Phase 8 完成後的結果（T057–T063，人工驗證發現的 CSV 答案欄 Excel 型別防護）

| 項目 | 修訂前 | 修訂後 |
|------|--------|--------|
| 後端測試 | 1052 passed | **1114 passed**（新增 62：`test_csv_excel_guard.py` 52 個新檔；`test_writeback_service.py` 末端新增 1 個參數化測試共 10 個案例） |
| 前端測試 | 267 passed（30 檔） | 267 passed（30 檔），一行未改 |

- **既有測試修訂：無**。規則只對先前測試沒涵蓋的答案值（`1/2`、`001` 等）加單引號；既有 `test_csv_export.py`、`test_export_api.py` 的案例（`=SUM(A1:A3)`、`-5`、中文、一般文字）結果都不變。`test_writeback_service.py` 只在 `test_writeback_values_differ_from_the_csv_values_for_formula_like_answers` 之前新增測試，沒有改動既有測試。
- 紅燈：`test_csv_excel_guard.py` 52 個中 22 個失敗（尚無 `guard_answer`、`guard_excel_text`，答案未加單引號）；其餘 30 個是「行為不變」的守門測試（一般整數與小數、文字答案、防注入不重複、題號與組別欄不受影響），以突變 (1)、(6)、(8) 證明測得到。寫回對照的 10 個案例一開始就綠燈（寫回本來就是 RAW），以突變 (7) 證明測得到。
- 突變（`csv_export.py` 原 sha256 `162d431b…`、`writeback.py` 原 sha256 `7e41549d…`，皆還原並比對一致）：(1) 題號欄也套用 → 1 紅；(2) 漏前導零 → 9 紅；(3) 漏斜線日期 → 5 紅；(4) 漏冒號時間 → 2 紅；(5) 漏科學記號 → 3 紅；(6) `42` 也加單引號 → 6 紅；(7) 寫回路徑誤用 `guard_answer` → 14 紅；(8) 已被防注入處理的答案又重複加單引號 → 3 紅。
