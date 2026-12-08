import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tavily_mux.common.security import SecretManager, generate_admin_secret, hash_admin_secret
from tavily_mux.persistence.models import User
from tavily_mux.services.access import lock_groups
from tavily_mux.services.authentication import ensure_secret_available
from tavily_mux.services.errors import ConflictError, NotFoundError
from tavily_mux.services.identity_models import (
    UserCreate,
    UserCreated,
    UserResponse,
    UserUpdate,
)


def list_users(session: Session) -> list[UserResponse]:
    return [
        UserResponse.model_validate(row)
        for row in session.scalars(select(User).order_by(User.created_at))
    ]


def _get_user(session: Session, user_id: str) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    return user


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ConflictError("User name or login secret already exists") from error


def create_user(session: Session, manager: SecretManager, payload: UserCreate) -> UserCreated:
    lock_groups(session, [payload.group_id])
    secret = generate_admin_secret()
    fingerprint = ensure_secret_available(session, manager, secret)
    user = User(
        id=secrets.token_hex(12),
        name=payload.name.strip(),
        group_id=payload.group_id,
        scope=payload.scope,
        secret_hash=hash_admin_secret(secret),
        secret_fingerprint=fingerprint,
    )
    session.add(user)
    _commit(session)
    return UserCreated(**UserResponse.model_validate(user).model_dump(), secret=secret)


def update_user(session: Session, user_id: str, payload: UserUpdate) -> UserResponse:
    if payload.group_id is not None:
        lock_groups(session, [payload.group_id])
    user = _get_user(session, user_id)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(user, field, value.strip() if field == "name" else value)
    user.session_version += 1
    _commit(session)
    return UserResponse.model_validate(user)


def reset_user_secret(session: Session, manager: SecretManager, user_id: str) -> str:
    user = _get_user(session, user_id)
    secret = generate_admin_secret()
    user.secret_fingerprint = ensure_secret_available(
        session, manager, secret, exclude_user_id=user_id
    )
    user.secret_hash = hash_admin_secret(secret)
    user.session_version += 1
    _commit(session)
    return secret


def delete_user(session: Session, user_id: str) -> None:
    session.delete(_get_user(session, user_id))
    session.commit()
