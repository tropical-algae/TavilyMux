import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tavily_mux.common.security import SecretManager, hash_admin_secret, verify_admin_secret
from tavily_mux.domain.access import AccessContext
from tavily_mux.domain.enums import ScopeType
from tavily_mux.persistence.models import AdminCredential, User
from tavily_mux.services.errors import AuthenticationError, ConflictError


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(24)


def user_context(user: User) -> AccessContext:
    return AccessContext(
        user.id, user.name, ScopeType(user.scope), user.group_id, user.session_version
    )


def admin_context(admin: AdminCredential) -> AccessContext:
    return AccessContext(
        str(admin.id), "Administrator", ScopeType.ADMIN, None, admin.session_version
    )


def authenticate(session: Session, manager: SecretManager, secret: str) -> AccessContext:
    fingerprint = manager.digest(secret, purpose="user-login")
    user = session.scalar(select(User).where(User.secret_fingerprint == fingerprint))
    if user is not None and user.enabled and verify_admin_secret(secret, user.secret_hash):
        return user_context(user)
    admin = session.get(AdminCredential, 1)
    if admin is not None and verify_admin_secret(secret, admin.secret_hash):
        return admin_context(admin)
    raise AuthenticationError("Invalid management key")


def ensure_secret_available(
    session: Session,
    manager: SecretManager,
    secret: str,
    *,
    exclude_user_id: str | None = None,
    exclude_admin: bool = False,
) -> str:
    fingerprint = manager.digest(secret, purpose="user-login")
    query = select(User.id).where(User.secret_fingerprint == fingerprint)
    if exclude_user_id is not None:
        query = query.where(User.id != exclude_user_id)
    if session.scalar(query) is not None:
        raise ConflictError("This login secret is already in use")
    admin = session.get(AdminCredential, 1)
    if not exclude_admin and admin and verify_admin_secret(secret, admin.secret_hash):
        raise ConflictError("This login secret is already in use")
    return fingerprint


def change_secret(
    session: Session,
    manager: SecretManager,
    actor: AccessContext,
    *,
    current_secret: str,
    new_secret: str,
) -> None:
    row = session.get(AdminCredential, 1) if actor.is_admin else session.get(User, actor.id)
    if row is None or not verify_admin_secret(current_secret, row.secret_hash):
        raise AuthenticationError("Invalid management key")
    fingerprint = ensure_secret_available(
        session,
        manager,
        new_secret,
        exclude_user_id=None if actor.is_admin else actor.id,
        exclude_admin=actor.is_admin,
    )
    row.secret_hash = hash_admin_secret(new_secret)
    row.session_version += 1
    if isinstance(row, User):
        row.secret_fingerprint = fingerprint
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ConflictError("This login secret is already in use") from error
