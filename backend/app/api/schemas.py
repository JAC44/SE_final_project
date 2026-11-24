from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.domain.group import GroupSummary


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class GroupSummaryOut(CamelModel):
    code: str
    member_count: int


def to_group_summary_out(summary: GroupSummary) -> GroupSummaryOut:
    return GroupSummaryOut(code=summary.code, member_count=summary.member_count)


class ErrorDetail(CamelModel):
    code: str
    message: str


class ErrorBody(CamelModel):
    error: ErrorDetail


class TeacherLoginRequest(CamelModel):
    account: str = ""
    password: str = ""


class TeacherLoginResponse(CamelModel):
    session_token: str
    role: str
    phase: str
    groups: list[GroupSummaryOut]


class JoinRequest(CamelModel):
    group_code: str = ""


class JoinResponse(CamelModel):
    session_token: str
    role: str
    group: str
    phase: str


class PhaseResponse(CamelModel):
    phase: str
    changed_at: str


class PhaseChangeResponse(CamelModel):
    accepted: bool
    phase: str


class GroupCreateRequest(CamelModel):
    code: str = ""


class GroupRenameRequest(CamelModel):
    new_code: str = ""


class GroupsResponse(CamelModel):
    groups: list[GroupSummaryOut]
    kicked_members: int | None = None


# ---- 子功能 3＋4：送出答案 ----


class SubmitAnswersRequest(CamelModel):
    """只讀題號與各格答案；其他欄位（時間、順位…）一律忽略（research R3）。"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")

    question_number: str
    answers: list[str]


class SubmitAnswersResponse(BaseModel):
    """view 由 ViewProjector 產生，原樣回傳（不經欄位轉換，避免丟失或改名）。"""

    accepted: bool
    view: dict


# ---- 子功能 3＋4：結果確認 ----


class SetDecisionRequest(CamelModel):
    """kind 只接受 WINNER、NO_CORRECT；其他值或缺欄位一律 422 VALIDATION_ERROR。"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")

    question_number: str
    kind: Literal["WINNER", "NO_CORRECT"]
    winner_group: str | None = None


class DecisionOut(CamelModel):
    question_number: str
    kind: str
    winner_group: str | None
    is_default: bool


class SetDecisionResponse(CamelModel):
    decision: DecisionOut
    changed: bool


# ---- 子功能 2：匯入題目 ----


class ImportRequest(CamelModel):
    source: str = ""


class LayoutOut(CamelModel):
    sheet_name: str
    header_row: int | None
    number_column: str
    answer_column: str
    description_column: str | None  # 欄字母；沒有敘述欄（含備援辨識）為 null（003）
    detected_by: str


class AnswerCellOut(CamelModel):
    cell: str  # 工作表!儲存格，與 answerCells 同位置的值相同
    description: str  # 純文字，可為 ""，最多 500 字
    description_truncated: bool


class QuestionOut(CamelModel):
    number: str
    answer_cells: list[str]
    answer_cell_details: list[AnswerCellOut]  # 長度與順序同 answerCells（003）


class ImportSummaryOut(CamelModel):
    title: str
    question_count: int
    answer_cell_count: int
    questions: list[QuestionOut]
    layouts: list[LayoutOut]
    imported_at: str


class ServiceAccountOut(CamelModel):
    configured: bool
    email: str | None
    setup_hint: str


class ImportStatusOut(CamelModel):
    service_account: ServiceAccountOut
    current: ImportSummaryOut | None
    import_in_progress: bool
