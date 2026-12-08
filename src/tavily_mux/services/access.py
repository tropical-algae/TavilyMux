from sqlalchemy import delete, select, true, update
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from tavily_mux.domain.access import AccessContext
from tavily_mux.persistence.models import Group, Pool, PoolGroup
from tavily_mux.services.errors import AuthorizationError, ConflictError, NotFoundError


def visible_pool_ids(actor: AccessContext):
    statement = select(PoolGroup.pool_id)
    if not actor.is_admin:
        statement = statement.where(PoolGroup.group_id == actor.group_id)
    return statement


def pool_visibility(actor: AccessContext, pool_column) -> ColumnElement[bool]:
    return true() if actor.is_admin else pool_column.in_(visible_pool_ids(actor))


def require_pool_access(session: Session, actor: AccessContext, pool_id: str) -> Pool:
    pool = session.scalar(
        select(Pool).where(Pool.id == pool_id, pool_visibility(actor, Pool.id))
    )
    if pool is None:
        raise NotFoundError("Pool not found")
    return pool


def lock_groups(session: Session, group_ids: list[str]) -> None:
    # A no-op UPDATE also acquires a write lock on SQLite; FOR UPDATE alone would not.
    for group_id in sorted(set(group_ids)):
        result = session.execute(
            update(Group).where(Group.id == group_id).values(updated_at=Group.updated_at)
        )
        if result.rowcount != 1:  # type: ignore[attr-defined]
            raise NotFoundError("Group not found")


def set_pool_groups(
    session: Session, actor: AccessContext, pool_id: str, group_ids: list[str]
) -> None:
    selected = set(group_ids)
    if not selected:
        raise ConflictError("A pool must belong to at least one group")
    if not actor.is_admin and selected != {actor.group_id}:
        raise AuthorizationError("You can only assign your own group")
    lock_groups(session, list(selected))
    existing = set(
        session.scalars(select(PoolGroup.group_id).where(PoolGroup.pool_id == pool_id))
    )
    # Memberships in other groups remain unchanged for ordinary users.
    removed = existing - selected if actor.is_admin else set()
    if removed:
        session.execute(
            delete(PoolGroup).where(
                PoolGroup.pool_id == pool_id, PoolGroup.group_id.in_(removed)
            )
        )
    for group_id in selected - existing:
        session.add(PoolGroup(pool_id=pool_id, group_id=group_id))
