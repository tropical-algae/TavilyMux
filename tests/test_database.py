from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, inspect, select

from tavily_mux.common.config import Settings
from tavily_mux.common.time import utc_now
from tavily_mux.persistence.database import Database, DatabaseConnectionError
from tavily_mux.persistence.initialize import initialize_database
from tavily_mux.persistence.url import DatabaseConfigurationError, normalize_database_url
from tavily_mux.services.bootstrap import bootstrap_application


@pytest.mark.parametrize(
    ("value", "expected_driver"),
    [
        ("sqlite:///data.db", "sqlite+pysqlite"),
        ("mysql://user:password@db/app", "mysql+pymysql"),
        ("mysql+pymysql://user:password@db/app", "mysql+pymysql"),
        ("pgsql://user:password@db/app", "postgresql+psycopg"),
        ("postgres://user:password@db/app", "postgresql+psycopg"),
        ("postgresql://user:password@db/app", "postgresql+psycopg"),
        ("postgresql+psycopg://user:password@db/app", "postgresql+psycopg"),
    ],
)
def test_normalize_database_url_selects_bundled_driver(
    value: str,
    expected_driver: str,
) -> None:
    assert normalize_database_url(value).drivername == expected_driver


@pytest.mark.parametrize(
    ("value", "expected_backend"),
    [
        ("mysql://user:password@db/app", "mysql"),
        ("postgresql://user:password@db/app", "postgresql"),
    ],
)
def test_database_loads_external_database_driver(
    value: str,
    expected_backend: str,
) -> None:
    database = Database(value)
    try:
        assert database.engine.dialect.name == expected_backend
    finally:
        database.close()


@pytest.mark.parametrize(
    "value",
    [
        "oracle://user:password@db/app",
        "mysql+asyncmy://user:password@db/app",
        "postgresql+asyncpg://user:password@db/app",
        "not a database url",
    ],
)
def test_normalize_database_url_rejects_unsupported_or_invalid_url(value: str) -> None:
    with pytest.raises(DatabaseConfigurationError):
        normalize_database_url(value)


def test_initialize_database_migrates_new_database(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'app.db'}"

    first = initialize_database(database_url, auto_migrate=True)
    try:
        assert first.schema_existed is False
        schema = inspect(first.database.engine)
        assert schema.has_table("admin_credentials")
        assert schema.has_table("alembic_version")
        snapshot_columns = {column["name"] for column in schema.get_columns("usage_snapshots")}
        assert {"source", "effective_remaining"} <= snapshot_columns
        snapshot_indexes = {index["name"] for index in schema.get_indexes("usage_snapshots")}
        assert "ix_usage_snapshots_key_source_time" in snapshot_indexes
    finally:
        first.database.close()

    second = initialize_database(database_url, auto_migrate=True)
    try:
        assert second.schema_existed is True
    finally:
        second.database.close()


def test_quota_timeline_migration_backfills_legacy_snapshots(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'legacy.db'}")
    migration_root = (
        Path(__file__).parents[1] / "src" / "tavily_mux" / "persistence" / "migrations"
    )
    config = Config()
    config.set_main_option("script_location", str(migration_root))

    try:
        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "73f51ca48d20")

        metadata = MetaData()
        metadata.reflect(bind=database.engine)
        now = utc_now()
        with database.engine.begin() as connection:
            connection.execute(
                metadata.tables["system_settings"]
                .insert()
                .values(
                    id=1,
                    upstream_base_url="https://api.tavily.com",
                    allow_direct_fallback=False,
                    monitor_interval_seconds=300,
                    request_timeout_seconds=60,
                    max_attempts=3,
                    log_retention_days=30,
                    created_at=now,
                    updated_at=now,
                )
            )
            connection.execute(
                metadata.tables["pools"]
                .insert()
                .values(
                    id="pool-legacy",
                    name="legacy",
                    enabled=True,
                    strategy="max_remaining",
                    created_at=now,
                    updated_at=now,
                )
            )
            connection.execute(
                metadata.tables["tavily_keys"]
                .insert()
                .values(
                    id="key-legacy",
                    pool_id="pool-legacy",
                    name="legacy",
                    encrypted_key="encrypted",
                    fingerprint="fingerprint",
                    enabled=True,
                    status="available",
                    request_count=0,
                    success_count=0,
                    failure_count=0,
                    created_at=now,
                    updated_at=now,
                )
            )
            connection.execute(
                metadata.tables["usage_snapshots"]
                .insert()
                .values(
                    key_id="key-legacy",
                    captured_at=now,
                    usage=20,
                    usage_limit=None,
                    account_plan_usage=20,
                    account_plan_limit=100,
                    paygo_usage=0,
                    paygo_limit=None,
                    status="available",
                )
            )

        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

        migrated = MetaData()
        migrated.reflect(bind=database.engine)
        with database.engine.connect() as connection:
            snapshot = (
                connection.execute(select(migrated.tables["usage_snapshots"])).mappings().one()
            )
            settings = (
                connection.execute(select(migrated.tables["system_settings"])).mappings().one()
            )
        assert snapshot["source"] == "legacy"
        assert snapshot["effective_remaining"] == 80
        assert settings["monitor_interval_seconds"] == 900
    finally:
        database.close()


def test_initialize_database_fails_eagerly_when_database_is_unreachable(
    tmp_path: Path,
) -> None:
    database_url = f"sqlite:///{tmp_path / 'missing' / 'app.db'}"

    with pytest.raises(DatabaseConnectionError, match="Unable to connect to sqlite"):
        initialize_database(database_url, auto_migrate=True)


def test_application_bootstrap_stops_before_generating_secrets_when_database_fails(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    settings = Settings(
        DATA_DIR=data_dir,
        DATABASE_URL=f"sqlite:///{tmp_path / 'missing' / 'app.db'}",
    )

    with pytest.raises(DatabaseConnectionError):
        bootstrap_application(settings)

    assert not (data_dir / "master.key").exists()
