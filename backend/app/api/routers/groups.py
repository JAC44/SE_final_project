"""組別管理。只用 require_teacher 檢查身分；是否為「準備中」由 GroupRegistry 在鎖內檢查。"""

from fastapi import APIRouter, Depends

from app.api.schemas import (
    GroupCreateRequest,
    GroupRenameRequest,
    GroupsResponse,
    to_group_summary_out,
)
from app.deps import require_teacher
from app.state import AppState, get_state

router = APIRouter(prefix="/api/groups", dependencies=[Depends(require_teacher)])


def _groups(state: AppState, kicked: int | None = None) -> GroupsResponse:
    return GroupsResponse(
        groups=[to_group_summary_out(g) for g in state.group_registry.list_with_member_counts()],
        kicked_members=kicked,
    )


@router.get("", response_model=GroupsResponse, response_model_exclude_none=True)
async def list_groups(state: AppState = Depends(get_state)):
    return _groups(state)


@router.post("", status_code=201, response_model=GroupsResponse, response_model_exclude_none=True)
async def add_group(body: GroupCreateRequest, state: AppState = Depends(get_state)):
    await state.group_registry.add_group(body.code)
    return _groups(state)


@router.patch("/{code}", response_model=GroupsResponse, response_model_exclude_none=True)
async def rename_group(code: str, body: GroupRenameRequest, state: AppState = Depends(get_state)):
    kicked = await state.group_registry.rename_group(code, body.new_code)
    return _groups(state, len(kicked))


@router.delete("/{code}", response_model=GroupsResponse, response_model_exclude_none=True)
async def remove_group(code: str, state: AppState = Depends(get_state)):
    kicked = await state.group_registry.remove_group(code)
    return _groups(state, len(kicked))
