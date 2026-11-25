"""ViewProjector：給前端的題目、提交、判定、結果資料的唯一來源（research R6）。

``GET /api/view``、``POST /api/answers`` 的成功回應、WebSocket ``snapshot.view`` 與 ``view_updated.view``
都呼叫 :meth:`ViewProjector.project`。採白名單：逐欄位建立新的 dict，不把領域物件整個序列化，
所以日後新增領域欄位不會意外外洩。欄位與每個「角色 × 階段」可含的內容見
``specs/004-answering-and-results/contracts/view-projection.md``。

必須在持有 ``activity_lock`` 時呼叫，才能保證各份資料（階段、題庫、提交）來自同一個瞬間。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.domain.answer import DecisionKind
from app.domain.export import iso_utc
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
        view: dict = {"role": "teacher", "phase": phase.name}
        if phase is ActivityPhase.PREPARING:
            return view  # 題庫摘要沿用子功能 2 的 questions_updated 與 import-status
        view["groups"] = [g.code for g in self.state.group_registry.list_with_member_counts()]
        view["board"] = self._board()
        if phase is ActivityPhase.ENDED:
            view["decisions"] = self._decisions()
        elif phase is ActivityPhase.RESULT_PUBLISHED:
            view["results"] = self._results()
            export = self._export_block()
            if export is not None:
                view["export"] = export
        return view

    def _export_block(self) -> dict | None:
        """老師「結果已公布」view 的匯出與寫回狀態（只給老師，學生 view 永遠沒有）。

        沒有任何匯出或寫回紀錄時省略整個區塊（畫面視為：未匯出、沒有寫回進行中、沒有上次結果）。
        """
        export = self.state.export_state
        if (
            export.csv_exported_at is None
            and not export.writeback_in_progress
            and export.last_writeback is None
        ):
            return None
        last = export.last_writeback
        return {
            "csvExportedAt": iso_utc(export.csv_exported_at),
            "writeback": {
                "inProgress": export.writeback_in_progress,
                "last": last.to_dict() if last is not None else None,
            },
        }

    def _board(self) -> list[dict]:
        """每題 × 每組：依題目順序；submissions 依 rank；不含 submittedBy、receivedSeq。"""
        return [
            {
                "question": question_view(q),
                "submissions": self._submission_views(q.number),
            }
            for q in self._bank_questions()
        ]

    def _decisions(self) -> list[dict]:
        return [
            {
                "questionNumber": d.question_number,
                "kind": d.kind.value,
                "winnerGroup": d.winner_group,
                "isDefault": d.is_default,
            }
            for d in self.state.decision_book.all()
        ]

    def _results(self) -> list[dict]:
        """公布結果（學生與老師相同）：每題敘述、判定、各組答案與 rank。"""
        results = []
        for q in self._bank_questions():
            decision = self.state.decision_book.get(q.number)
            results.append(
                {
                    "question": question_view(q),
                    "decision": {
                        "kind": decision.kind.value if decision else DecisionKind.NO_CORRECT.value,
                        "winnerGroup": decision.winner_group if decision else None,
                    },
                    "submissions": self._submission_views(q.number),
                }
            )
        return results

    def _submission_views(self, number: str) -> list[dict]:
        return [
            {"group": s.group_code, "rank": s.rank, "answers": [a.text for a in s.answers]}
            for s in self.state.submission_book.submissions_of(number)
        ]

    def _bank_questions(self) -> list[Question]:
        imported = self.state.question_bank.current()
        return list(imported.questions) if imported is not None else []

    # ---- 學生 ----

    def _student_view(self, student: StudentMember, phase: ActivityPhase) -> dict:
        view: dict = {"role": "student", "phase": phase.name, "group": student.group_code}
        if phase is ActivityPhase.ANSWERING:
            view["questions"] = self._questions()
            view["ownSubmissions"] = self._own_submissions(student)
        elif phase is ActivityPhase.ENDED:
            view["awaitingConfirmation"] = True
        elif phase is ActivityPhase.RESULT_PUBLISHED:
            view["results"] = self._results()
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
