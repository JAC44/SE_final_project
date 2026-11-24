"""SubmissionService：整題送出，不可分割（research R1–R3）。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.domain.activity import utcnow
from app.domain.answer import MAX_ANSWER_LENGTH, Answer, Submission, normalize_answer
from app.domain.phase import ActivityPhase
from app.domain.session import StudentMember
from app.domain.text_length import count_graphemes

if TYPE_CHECKING:
    from app.state import AppState


class SubmitRejection(Exception):
    """送出被拒絕。伺服器狀態完全不變、不推送。

    code 與 contracts/http-api.md 的錯誤代碼相同；empty_cells、too_long_cells 是 sub_index（1 起算）。
    """

    def __init__(
        self,
        code: str,
        *,
        phase: str | None = None,
        expected: int | None = None,
        empty_cells: list[int] | None = None,
        too_long_cells: list[int] | None = None,
    ):
        super().__init__(code)
        self.code = code
        self.phase = phase  # 階段錯誤時附上目前階段名稱
        self.expected = expected  # CELL_COUNT_MISMATCH：該題的作答格數
        self.empty_cells = empty_cells or []
        self.too_long_cells = too_long_cells or []


class SubmissionService:
    def __init__(self, state: "AppState"):
        self.state = state

    async def submit(self, member: StudentMember, number: str, texts: list[str]) -> Submission:
        """依序檢查（research R2）後一次寫入。步驟 1–7 之間沒有任何 await：不會被插隊。"""
        state = self.state
        async with state.activity_lock:
            # 1. 階段
            phase = state.activity.phase
            if phase is ActivityPhase.PREPARING:
                raise SubmitRejection("ANSWERING_NOT_OPEN", phase=phase.name)
            if phase is not ActivityPhase.ANSWERING:
                raise SubmitRejection("ANSWERING_CLOSED", phase=phase.name)

            # 2. 題號存在
            imported = state.question_bank.current()
            question = next((q for q in imported.questions if q.number == number), None) if imported else None
            if question is None:
                raise SubmitRejection("QUESTION_NOT_FOUND")

            # 3. 本組是否已送出此題（排在內容檢查之前：同組成員最需要知道「已經送過了」）
            group = member.group_code
            if state.submission_book.find(number, group) is not None:
                raise SubmitRejection("ALREADY_SUBMITTED")

            # 4. 作答格數
            expected = len(question.answer_cells)
            if len(texts) != expected:
                raise SubmitRejection("CELL_COUNT_MISMATCH", expected=expected)

            # 5. 正規化並驗證每一格：收集所有空白格與過長格，任一不合格就整筆拒絕
            normalized = [normalize_answer(t) for t in texts]
            empty = [i for i, t in enumerate(normalized, start=1) if not t]
            too_long = [
                i
                for i, t in enumerate(normalized, start=1)
                if t and count_graphemes(t) > MAX_ANSWER_LENGTH
            ]
            if empty:
                raise SubmitRejection("INCOMPLETE_ANSWER", empty_cells=empty, too_long_cells=too_long)
            if too_long:
                raise SubmitRejection("ANSWER_TOO_LONG", too_long_cells=too_long)

            # 6. 序號與順位（只在鎖內由伺服器指派）
            received_seq, rank = state.submission_book.ranking.assign(number)

            # 7. 建立不可變的 Submission，單一指派加入
            submission = Submission(
                question_number=number,
                group_code=group,
                answers=tuple(Answer(i, t) for i, t in enumerate(normalized, start=1)),
                submitted_by=member.session_id,
                received_seq=received_seq,
                rank=rank,
                received_at=utcnow(),
            )
            state.submission_book.add(submission)

            # 8. 推送：只給送出組的成員與全部老師（仍在鎖內，順序與順位一致）
            broadcaster = state.answer_broadcaster
            await broadcaster.push_views(broadcaster.group_members_and_teachers(group))
            return submission
