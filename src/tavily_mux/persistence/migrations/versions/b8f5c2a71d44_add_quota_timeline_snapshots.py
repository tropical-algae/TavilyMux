"""add sourced quota timeline snapshots

Revision ID: b8f5c2a71d44
Revises: 73f51ca48d20
Create Date: 2026-10-31 00:00:00.000000
"""

from collections.abc import Mapping, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8f5c2a71d44"
down_revision: str | Sequence[str] | None = "73f51ca48d20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "usage_snapshots",
        sa.Column(
            "source",
            sa.String(length=32),
            server_default="legacy",
            nullable=False,
        ),
    )
    op.add_column(
        "usage_snapshots",
        sa.Column("effective_remaining", sa.Integer(), nullable=True),
    )
    _backfill_effective_remaining()
    # MySQL uses this index to support the key_id foreign key. Install its
    # replacement first so the foreign key remains indexed during the upgrade.
    op.create_index(
        "ix_usage_snapshots_key_source_time",
        "usage_snapshots",
        ["key_id", "source", "captured_at"],
        unique=False,
    )
    op.drop_index("ix_usage_snapshots_key_time", table_name="usage_snapshots")
    op.execute(
        sa.text(
            "UPDATE system_settings SET monitor_interval_seconds = 900 "
            "WHERE monitor_interval_seconds = 300"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE system_settings SET monitor_interval_seconds = 300 "
            "WHERE monitor_interval_seconds = 900"
        )
    )
    op.create_index(
        "ix_usage_snapshots_key_time",
        "usage_snapshots",
        ["key_id", "captured_at"],
        unique=False,
    )
    op.drop_index(
        "ix_usage_snapshots_key_source_time",
        table_name="usage_snapshots",
    )
    op.drop_column("usage_snapshots", "effective_remaining")
    op.drop_column("usage_snapshots", "source")


def _backfill_effective_remaining() -> None:
    snapshots = sa.table(
        "usage_snapshots",
        sa.column("id", sa.Integer()),
        sa.column("usage", sa.Integer()),
        sa.column("usage_limit", sa.Integer()),
        sa.column("account_plan_usage", sa.Integer()),
        sa.column("account_plan_limit", sa.Integer()),
        sa.column("paygo_usage", sa.Integer()),
        sa.column("paygo_limit", sa.Integer()),
        sa.column("effective_remaining", sa.Integer()),
    )
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(
            snapshots.c.id,
            snapshots.c.usage,
            snapshots.c.usage_limit,
            snapshots.c.account_plan_usage,
            snapshots.c.account_plan_limit,
            snapshots.c.paygo_usage,
            snapshots.c.paygo_limit,
        )
    ).mappings()
    for row in rows:
        connection.execute(
            snapshots.update()
            .where(snapshots.c.id == row["id"])
            .values(effective_remaining=_effective_remaining(row))
        )


def _effective_remaining(row: Mapping[str, int | None]) -> int | None:
    key_remaining = _remaining(row["usage"], row["usage_limit"])
    plan_remaining = _remaining(
        row["account_plan_usage"],
        row["account_plan_limit"],
    )
    paygo_remaining = _remaining(row["paygo_usage"], row["paygo_limit"])

    account_remaining = plan_remaining
    if account_remaining is not None and paygo_remaining is not None:
        account_remaining += paygo_remaining

    key_unknown = row["usage_limit"] is not None and key_remaining is None
    account_unknown = (
        row["account_plan_limit"] is not None and plan_remaining is None
    ) or (row["paygo_limit"] is not None and paygo_remaining is None)
    constraints = []
    if row["usage_limit"] is not None and key_remaining is not None:
        constraints.append(key_remaining)
    if account_remaining is not None:
        constraints.append(account_remaining)
    if 0 in constraints:
        return 0
    if key_unknown or account_unknown:
        return None
    return min(constraints) if constraints else None


def _remaining(usage: int | None, limit: int | None) -> int | None:
    if usage is None or limit is None:
        return None
    return max(limit - usage, 0)
