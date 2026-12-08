import os
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import MetaData, inspect, select

from tavily_mux.common.security import SecretManager, hash_admin_secret, verify_admin_secret
from tavily_mux.common.time import utc_now
from tavily_mux.domain.access import DEFAULT_GROUP_ID
from tavily_mux.persistence.base import Base
from tavily_mux.persistence.database import Database
from tavily_mux.services.authentication import authenticate
from tavily_mux.services.groups import delete_group, save_group
from tavily_mux.services.identity_models import GroupCreate, GroupMigration, UserCreate
from tavily_mux.services.users import create_user


@pytest.mark.parametrize("backend", ["sqlite", "mysql", "postgresql"])
def test_identity_upgrade_preserves_existing_data_and_supports_management(
    tmp_path: Path, backend: str
):
    if backend == "sqlite":
        url = f"sqlite:///{tmp_path / 'upgrade.db'}"
    else:
        url = os.environ.get(f"TAVILY_MUX_TEST_{backend.upper()}_URL", "")
        if not url:
            pytest.skip(f"No disposable {backend} database configured")
    database = Database(url)
    config = Config()
    config.set_main_option(
        "script_location",
        str(Path(__file__).parents[1] / "src/tavily_mux/persistence/migrations"),
    )
    try:
        assert not inspect(database.engine).get_table_names(), (
            "Migration test requires an empty disposable database"
        )
        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "b8f5c2a71d44")
            old = MetaData()
            old.reflect(bind=connection)
            now = utc_now()
            admin_hash = hash_admin_secret("legacy-admin-secret")
            connection.execute(
                old.tables["admin_credentials"]
                .insert()
                .values(
                    id=1,
                    secret_hash=admin_hash,
                    session_version=4,
                    created_at=now,
                    updated_at=now,
                )
            )
            connection.execute(
                old.tables["pools"]
                .insert()
                .values(
                    id="legacy-pool",
                    name="Legacy",
                    enabled=True,
                    strategy="random",
                    created_at=now,
                    updated_at=now,
                )
            )
            connection.execute(
                old.tables["relay_keys"]
                .insert()
                .values(
                    id="legacy-relay",
                    pool_id="legacy-pool",
                    name="default",
                    secret_hash="unchanged-relay-hash",
                    enabled=True,
                    created_at=now,
                    updated_at=now,
                )
            )
            connection.execute(
                old.tables["proxy_requests"]
                .insert()
                .values(
                    id="legacy-request",
                    pool_id="legacy-pool",
                    created_at=now,
                    attempt_count=1,
                    method="POST",
                    endpoint="search",
                    path="/search",
                )
            )
            command.upgrade(config, "head")
        from tavily_mux.persistence.models import (
            AdminCredential,
            Group,
            PoolGroup,
            ProxyRequest,
            RelayKey,
        )

        with database.session() as session:
            admin = session.get(AdminCredential, 1)
            assert admin is not None
            assert admin.secret_hash == admin_hash
            assert verify_admin_secret("legacy-admin-secret", admin.secret_hash)
            assert admin.session_version == 5
            assert session.get(Group, DEFAULT_GROUP_ID) is not None
            assert (
                session.scalar(
                    select(PoolGroup.group_id).where(PoolGroup.pool_id == "legacy-pool")
                )
                == DEFAULT_GROUP_ID
            )
            relay = session.get(RelayKey, "legacy-relay")
            request = session.get(ProxyRequest, "legacy-request")
            assert relay is not None
            assert relay.secret_hash == "unchanged-relay-hash"
            assert request is not None
            assert request.pool_id == "legacy-pool"
            manager = SecretManager.load(tmp_path, None)
            group = save_group(session, GroupCreate(name="Migrated group"))
            user = create_user(
                session, manager, UserCreate(name="Editor", group_id=group.id, scope="USER")
            )
            assert authenticate(session, manager, user.secret).group_id == group.id
            delete_group(session, group.id, GroupMigration(users_target_id=DEFAULT_GROUP_ID))
            assert authenticate(session, manager, user.secret).group_id == DEFAULT_GROUP_ID
        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            assert not compare_metadata(MigrationContext.configure(connection), Base.metadata)
    finally:
        database.close()
