import secrets

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tavily_mux.domain.access import DEFAULT_GROUP_ID, AccessContext
from tavily_mux.persistence.models import Group, PoolGroup, User
from tavily_mux.services.access import lock_groups
from tavily_mux.services.errors import ConflictError, NotFoundError
from tavily_mux.services.identity_models import GroupCreate, GroupMigration, GroupResponse


def list_groups(session: Session, actor: AccessContext) -> list[GroupResponse]:
    query = select(Group).order_by(Group.created_at, Group.id)
    if not actor.is_admin:
        query = query.where(Group.id == actor.group_id)
    return [_response(session, row, counts=actor.is_admin) for row in session.scalars(query)]


def _response(session: Session, group: Group, *, counts: bool = True) -> GroupResponse:
    return GroupResponse(
        id=group.id,
        name=group.name,
        description=group.description,
        is_default=group.id == DEFAULT_GROUP_ID,
        user_count=(
            session.scalar(
                select(func.count()).select_from(User).where(User.group_id == group.id)
            )
            or 0
        )
        if counts
        else 0,
        pool_count=session.scalar(
            select(func.count()).select_from(PoolGroup).where(PoolGroup.group_id == group.id)
        )
        or 0,
    )


def save_group(
    session: Session, payload: GroupCreate, group_id: str | None = None
) -> GroupResponse:
    if group_id is None:
        group = Group(id=secrets.token_hex(12), name=payload.name.strip())
        session.add(group)
    else:
        lock_groups(session, [group_id])
        existing = session.get(Group, group_id)
        if existing is None:
            raise NotFoundError("Group not found")
        group = existing
        group.name = payload.name.strip()
    group.description = payload.description
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ConflictError("Group name already exists") from error
    return _response(session, group)


def delete_group(session: Session, group_id: str, migration: GroupMigration) -> None:
    if group_id == DEFAULT_GROUP_ID:
        raise ConflictError("The default group cannot be deleted")
    targets = [
        value for value in (migration.users_target_id, migration.pools_target_id) if value
    ]
    if group_id in targets:
        raise ConflictError("Migration target must be a different group")
    lock_groups(session, [group_id, *targets])
    user_count = (
        session.scalar(select(func.count()).select_from(User).where(User.group_id == group_id))
        or 0
    )
    pool_ids = list(
        session.scalars(select(PoolGroup.pool_id).where(PoolGroup.group_id == group_id))
    )
    if user_count and not migration.users_target_id:
        raise ConflictError("Select a target group for the users")
    if pool_ids and not migration.pools_target_id:
        raise ConflictError("Select a target group for the pools")
    if user_count:
        session.execute(
            update(User)
            .where(User.group_id == group_id)
            .values(
                group_id=migration.users_target_id,
                session_version=User.session_version + 1,
            )
        )
    if pool_ids:
        existing = set(
            session.scalars(
                select(PoolGroup.pool_id).where(
                    PoolGroup.group_id == migration.pools_target_id,
                    PoolGroup.pool_id.in_(pool_ids),
                )
            )
        )
        session.add_all(
            [
                PoolGroup(pool_id=pool_id, group_id=migration.pools_target_id)
                for pool_id in pool_ids
                if pool_id not in existing
            ]
        )
        session.flush()
        session.execute(delete(PoolGroup).where(PoolGroup.group_id == group_id))
    session.execute(delete(Group).where(Group.id == group_id))
    session.commit()
