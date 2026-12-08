"""Add users and pool visibility groups.

Revision ID: c41b8a629d03
Revises: b8f5c2a71d44
"""

import sqlalchemy as sa
from alembic import op

revision = "c41b8a629d03"
down_revision = "b8f5c2a71d44"
branch_labels = None
depends_on = None


def upgrade() -> None:
    groups = op.create_table(
        "groups",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("secret_hash", sa.String(255), nullable=False),
        sa.Column("secret_fingerprint", sa.String(64), nullable=False, unique=True),
        sa.Column("group_id", sa.String(32), sa.ForeignKey("groups.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("session_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("scope IN ('USER', 'GUEST')", name="ck_users_scope"),
    )
    op.create_index("ix_users_group_id", "users", ["group_id"])
    op.create_table(
        "pool_groups",
        sa.Column("pool_id", sa.String(32), sa.ForeignKey("pools.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("group_id", sa.String(32), sa.ForeignKey("groups.id", ondelete="RESTRICT"), primary_key=True),
    )
    op.create_index("ix_pool_groups_group", "pool_groups", ["group_id", "pool_id"])
    op.execute(groups.insert().values(
        id="default", name="Default", description=None,
        created_at=sa.func.current_timestamp(), updated_at=sa.func.current_timestamp(),
    ))
    op.execute(sa.text("INSERT INTO pool_groups (pool_id, group_id) SELECT id, 'default' FROM pools"))
    op.execute(sa.text("UPDATE admin_credentials SET session_version = session_version + 1"))


def downgrade() -> None:
    op.drop_table("pool_groups")
    op.drop_table("users")
    op.drop_table("groups")
