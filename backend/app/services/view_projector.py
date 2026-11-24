"""ViewProjector：給前端的題目、提交、判定、結果資料的唯一來源（research R6）。

``GET /api/view``、``POST /api/answers`` 的成功回應、WebSocket ``snapshot.view`` 與 ``view_updated.view``
都呼叫 :meth:`ViewProjector.project`。採白名單：逐欄位建立新的 dict，不把領域物件整個序列化，
所以日後新增領域欄位不會意外外洩。欄位與每個「角色 × 階段」可含的內容見
``specs/004-answering-and-results/contracts/view-projection.md``。

必須在持有 ``activity_lock`` 時呼叫，才能保證各份資料（階段、題庫、提交）來自同一個瞬間。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.domain.phase import ActivityPhase
from app.domain.question import Question
from app.domain.session import ClientSession, StudentMember, TeacherSession

if TYPE_CHECKING:
    from app.state import AppState


def question_view(question: Question) -> dict:
    """QuestionView：只有題號、作答格數與各格敘述；不含工作表、儲存格位置或試算表 ID。"""
    return {
        "number": question.number,
        "cellCount": len(question.answer_cells),
        "cells": [
            {
                "index": cell.sub_index,
                "description": cell.description,
                "descriptionTruncated": cell.description_truncated,
            }
            for cell in question.answer_cells
        ],
    }


class ViewProjector:
    def __init__(self, state: "AppState"):
        self.state = state

    def project(self, session: ClientSession) -> dict:
        phase = self.state.activity.phase
        if isinstance(session, TeacherSession):
            return self._teacher_view(phase)
        if isinstance(session, StudentMember):
            return self._student_view(session, phase)
        raise TypeError("無法投影的連線身分")

    # ---- 老師 ----

    def _teacher_view(self, phase: ActivityPhase) -> dict:
        # 搶答中以後的作答狀況、判定與結果在階段 2（T029、T037）加入
        return {"role": "teacher", "phase": phase.name}

    # ---- 學生 ----

    def _student_view(self, student: StudentMember, phase: ActivityPhase) -> dict:
        view: dict = {"role": "student", "phase": phase.name, "group": student.group_code}
        if phase is ActivityPhase.ANSWERING:
            view["questions"] = self._questions()
            view["ownSubmissions"] = self._own_submissions(student)
        elif phase is ActivityPhase.ENDED:
            view["awaitingConfirmation"] = True
        return view

    def _own_submissions(self, student: StudentMember) -> list[dict]:
        """只含本組已送出的題目與答案；沒有 rank、receivedSeq、submittedBy、送出時間。"""
        return [
            {
                "questionNumber": s.question_number,
                "answers": [a.text for a in s.answers],
            }
            for s in self.state.submission_book.submissions_of_group(student.group_code)
        ]

    def _questions(self) -> list[dict]:
        imported = self.state.question_bank.current()
        if imported is None:
            return []
        return [question_view(q) for q in imported.questions]
