# Data Model: 子功能 3＋4 — 搶答流程與結果確認

沿用子功能 1（`Activity`、`ActivityPhase`、`ClientSession`、`StudentMember`、`TeacherSession`、`Group`）、
子功能 2 與 2 補充（`Question`、`AnswerCell`（含 `description`、`description_truncated`）、`QuestionBank`）。本文件只列**新增**與**修改**的部分。
全部資料只存在執行期記憶體（`AppState`），伺服器重啟後消失。

## 常數

| 名稱 | 值 | 位置 | 依據 |
|------|----|------|------|
| `MAX_ANSWER_LENGTH` | `200`（字素群數） | `backend/app/domain/answer.py` | spec FR-009、clarify Q4 |

## 值物件

### Answer（新增，不可變）

| 欄位 | 型別 | 規則 |
|------|------|------|
| `sub_index` | `int` | 題內順序，從 1 起，對應 `AnswerCell.sub_index` |
| `text` | `str` | 已正規化：`\r\n`、`\r` → `\n`，再 `strip()`；非空；`count_graphemes(text) <= 200`（research R4、R5） |

### Submission（新增，不可變，`frozen=True`）

| 欄位 | 型別 | 規則 |
|------|------|------|
| `question_number` | `str` | 題庫中存在的題號（顯示寫法） |
| `group_code` | `str` | 送出成員當下的組別（正式寫法） |
| `answers` | `tuple[Answer, ...]` | 長度 = 該題作答格數；依 `sub_index` 1..n 排列 |
| `submitted_by` | `str` | 送出成員的 sessionId；**只存在伺服器，任何投影都不輸出** |
| `received_seq` | `int` | 全域單調遞增，從 1 起（research R3） |
| `rank` | `int` | 同題順位，從 1 起，不重複、不跳號 |
| `received_at` | `datetime` | 伺服器時間，只供除錯；不用於排序 |

驗證不變式：同一題的 `rank` 集合 = `{1..n}`；同一題同一組最多一筆；`received_seq` 全域唯一。

### DecisionKind（新增，Enum）

`WINNER`（勝出組）、`NO_CORRECT`（無人答對）。

### ResultDecision（新增，不可變；變更時以新物件取代）

| 欄位 | 型別 | 規則 |
|------|------|------|
| `question_number` | `str` | 每題恰一筆（題組也只有一筆，clarify Q1） |
| `kind` | `DecisionKind` | |
| `winner_group` | `str \| None` | `kind=WINNER` 時必填，且必須是該題有送出的組別；`NO_CORRECT` 時為 `None` |
| `is_default` | `bool` | `init_defaults()` 建立時為 `True`；老師變更後為 `False` |

### ConfirmedResult（新增，供子功能 5）

| 欄位 | 型別 | 說明 |
|------|------|------|
| `question_number` | `str` | |
| `decision` | `ResultDecision` | |
| `winner_answers` | `tuple[Answer, ...] \| None` | 勝出組的各格答案；`NO_CORRECT` 為 `None` |

### SubmitRejection（新增，例外）

`code`（見 `contracts/http-api.md` 錯誤表）、`empty_cells: list[int]`、`too_long_cells: list[int]`（皆為 `sub_index`）。

## 儲存（服務層物件，掛在 `AppState`）

### SubmissionBook（新增）

| 成員 | 說明 |
|------|------|
| `_by_question: dict[str, list[Submission]]` | 每題依 `rank` 排列 |
| `_next_seq: int` | 下一個 `received_seq`，初始 1 |
| `find(number, group) -> Submission \| None` | |
| `submissions_of(number) -> list[Submission]` | 依 rank |
| `submissions_of_group(group) -> list[Submission]` | 依題目順序 |
| `add(submission)` | 單一指派加入；只能在持有 `activity_lock` 時呼叫 |
| `ranking: RankingService` | 同模組的 `RankingService.assign(number) -> (received_seq, rank)`：`next_seq` 全域遞增、rank = 該題已接受數 + 1；只在持有 `activity_lock` 時呼叫 |

### ResultDecisionBook（新增）

| 成員 | 說明 |
|------|------|
| `_by_question: dict[str, ResultDecision]` | |
| `_locked: bool` | 進入「結果已公布」後為 `True`，`set()` 一律拒絕 |
| `init_defaults(questions, submissions)` | 結束搶答時呼叫（鎖內） |
| `get(number)`、`all()`（依題目順序）、`set(decision)` | |

### AppState（修改）

新增 `submission_book: SubmissionBook`、`decision_book: ResultDecisionBook`、`submission_service`、`result_service`、`answer_broadcaster`。
`activity_lock` 仍是唯一的鎖（research R1）。

## 狀態轉換（沿用子功能 1，不新增階段）

```text
準備中 --開啟搶答（題數 > 0）--> 搶答中 --結束搶答--> 已結束 --公布結果--> 結果已公布（終止）
（由 005 修訂（D5）：已結束、結果已公布 --重新開始--> 準備中，見 specs/005-export-and-restart/data-model.md）
```

| 進入階段 | 本功能在同一把鎖內做的事 |
|----------|--------------------------|
| 搶答中 | 無資料變更；推送題目給所有學生（`view_updated`） |
| 已結束 | `decision_book.init_defaults()`；之後送出一律 `ANSWERING_CLOSED` |
| 結果已公布 | `decision_book` 鎖定；推送公布結果給所有人 |

| 資料 | 準備中 | 搶答中 | 已結束 | 結果已公布 |
|------|--------|--------|--------|------------|
| Submission | 無 | 可新增，不可修改 | 不可新增或修改 | 不可新增或修改 |
| ResultDecision | 無 | 無 | 預設值，可變更 | 固定 |

## 投影（給前端的資料）

給前端的所有題目、提交、判定、結果資料，只能由 `ViewProjector.project(session)` 產生（research R6）；欄位與每個「角色 × 階段」可含的內容見
[contracts/view-projection.md](./contracts/view-projection.md)。
