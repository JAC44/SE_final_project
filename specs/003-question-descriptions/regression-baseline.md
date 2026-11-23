# 回歸基準（T001）

在分支 `003-question-descriptions`、**尚未修改任何程式或測試**時建立（HEAD `c26d41e`，工作目錄乾淨）。T032 以此比對：
既有測試數量不得減少，新增的測試另計。本文件不記錄任何金鑰或環境變數值。

## 基準結果

| 項目 | 指令 | 結果 |
|------|------|------|
| 後端測試 | `cd backend; uv run pytest -q` | **335 passed** |
| 前端測試 | `cd frontend; npm test` | **70 passed**（9 個測試檔） |
| 前端建置 | `cd frontend; npm run build` | 通過（含 `tsc` 型別檢查） |

## 基準：各測試檔的測試數量

後端（28 個檔，共 335）：

| 測試檔 | 數量 | 測試檔 | 數量 |
|--------|------|--------|------|
| `tests/api/test_activity.py` | 7 | `tests/unit/test_import_in_progress_flag.py` | 7 |
| `tests/api/test_auth.py` | 8 | `tests/unit/test_import_service.py` | 5 |
| `tests/api/test_groups.py` | 7 | `tests/unit/test_import_vs_open_answering_race.py` | 10 |
| `tests/api/test_import_errors.py` | 22 | `tests/unit/test_phase.py` | 7 |
| `tests/api/test_key_not_configured.py` | 18 | `tests/unit/test_phase_manager.py` | 6 |
| `tests/api/test_no_cookies.py` | 2 | `tests/unit/test_service_account.py` | 13 |
| `tests/api/test_no_secrets_leak.py` | 3 | `tests/unit/test_session_registry.py` | 6 |
| `tests/api/test_questions_api.py` | 9 | `tests/unit/test_spreadsheet_model.py` | 52 |
| `tests/api/test_students_join.py` | 9 | `tests/ws/test_kicked.py` | 2 |
| `tests/unit/test_activity_lock_race.py` | 3 | `tests/ws/test_phase_broadcast.py` | 2 |
| `tests/unit/test_google_sheets_errors.py` | 27 | `tests/ws/test_questions_updated.py` | 3 |
| `tests/unit/test_group.py` | 4 | `tests/ws/test_student_channel.py` | 5 |
| `tests/unit/test_group_registry.py` | 12 | `tests/ws/test_teacher_snapshot.py` | 1 |
| `tests/unit/test_guided_notes_parser.py` | 80 | `tests/ws/test_ws_channel.py` | 5 |

前端（9 個檔，共 70）：

| 測試檔 | 數量 |
|--------|------|
| `src/features/question-import/QuestionImportPanel.test.tsx` | 35 |
| `src/features/teacher-console/GroupPanel.test.tsx` | 10 |
| `src/sync/PhaseSyncClient.test.ts` | 8 |
| `src/features/teacher-console/PhaseControls.test.tsx` | 5 |
| `src/features/student-join/StudentJoinPage.test.tsx` | 3 |
| `src/test/noBrowserStorage.test.tsx` | 3 |
| `src/features/student-activity/StudentActivityPage.test.tsx` | 2 |
| `src/features/teacher-auth/TeacherLoginPage.test.tsx` | 2 |
| `src/session/kicked.test.tsx` | 2 |

---

## T032 結果補記（實作完成後）

**日期**：2026-11-23｜HEAD 仍為 `c26d41e`（尚未 commit），工作目錄含本功能全部修改。

| 項目 | 基準（T001） | 完成後 | 說明 |
|------|--------------|--------|------|
| 後端測試 | 335 passed | **421 passed** | 新增 86 個（見下表） |
| 前端測試 | 70 passed | **91 passed** | 新增 21 個（見下表） |
| 前端建置 | 通過 | 通過（`tsc --noEmit` ＋ `vite build`） | |
| 既有測試檔的測試數量 | — | **全部與基準相同** | 逐檔比對：後端 28 個檔、前端 9 個檔，數量皆無變動 |
| 效能測試（SC-008） | — | 通過 | 100 題含敘述：讀取快照＋解析＋摘要遠低於 2 秒預算（約數十毫秒） |

新增的測試檔（皆為本功能新增）：

| 測試檔 | 數量 |
|--------|------|
| `backend/tests/unit/test_question_descriptions.py` | 71 |
| `backend/tests/unit/test_question_summary_descriptions.py` | 6 |
| `backend/tests/api/test_question_descriptions_api.py` | 5 |
| `backend/tests/ws/test_question_descriptions_ws.py` | 3 |
| `backend/tests/unit/test_question_descriptions_performance.py` | 1 |
| `frontend/src/features/question-import/QuestionDescriptions.test.tsx` | 19 |
| `frontend/src/features/question-import/noUnsafeHtml.test.ts` | 2 |

既有測試檔「一行不改」的檢查（`git diff --name-status main -- "*.test.*" backend/tests frontend/src/test`）：
唯一被修改的既有檔案是 `backend/tests/api/test_questions_api.py`，變更只在 `test_import_success_returns_summary` 內：
`questions` 與 `layouts` 兩個預期值（加入 `answerCellDetails`、`descriptionColumn`）與其上方各一行「由 003 修訂」註解，仍為 `==` 完全相等比對，該檔其餘 8 個測試未動。
其他列出的檔案都是新增（`A`）。`test_no_secrets_leak.py` 與 `noBrowserStorage.test.tsx` 未修改且通過（T031）。
