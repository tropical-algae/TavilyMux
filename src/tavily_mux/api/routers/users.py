from fastapi import APIRouter, Request, Response, status

from tavily_mux.api.dependencies import AdminDep, CsrfDep, SessionDep, get_context
from tavily_mux.services import users
from tavily_mux.services.identity_models import (
    SecretResponse,
    UserCreate,
    UserCreated,
    UserResponse,
    UserUpdate,
)

router = APIRouter()


@router.get("", response_model=list[UserResponse])
async def list_users(session: SessionDep, _: AdminDep):
    return users.list_users(session)


@router.post("", response_model=UserCreated, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate, request: Request, session: SessionDep, _: AdminDep, __: CsrfDep
):
    return users.create_user(session, get_context(request).secrets, payload)


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str, payload: UserUpdate, session: SessionDep, _: AdminDep, __: CsrfDep
):
    return users.update_user(session, user_id, payload)


@router.post("/{user_id}/reset-secret", response_model=SecretResponse)
async def reset_secret(
    user_id: str, request: Request, session: SessionDep, _: AdminDep, __: CsrfDep
):
    return SecretResponse(
        secret=users.reset_user_secret(session, get_context(request).secrets, user_id)
    )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: str, session: SessionDep, _: AdminDep, __: CsrfDep):
    users.delete_user(session, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
