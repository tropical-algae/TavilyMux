from fastapi import APIRouter, Response, status

from tavily_mux.api.dependencies import AdminDep, CsrfDep, SessionDep, ViewerDep
from tavily_mux.services import groups
from tavily_mux.services.identity_models import GroupCreate, GroupMigration, GroupResponse

router = APIRouter()


@router.get("", response_model=list[GroupResponse])
async def list_groups(session: SessionDep, actor: ViewerDep):
    return groups.list_groups(session, actor)


@router.post("", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
async def create_group(payload: GroupCreate, session: SessionDep, _: AdminDep, __: CsrfDep):
    return groups.save_group(session, payload)


@router.patch("/{group_id}", response_model=GroupResponse)
async def update_group(
    group_id: str, payload: GroupCreate, session: SessionDep, _: AdminDep, __: CsrfDep
):
    return groups.save_group(session, payload, group_id)


@router.post("/{group_id}/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(
    group_id: str, payload: GroupMigration, session: SessionDep, _: AdminDep, __: CsrfDep
):
    groups.delete_group(session, group_id, payload)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
