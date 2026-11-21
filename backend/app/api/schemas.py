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
