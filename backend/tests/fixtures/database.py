"""PostgreSQL fixtures: a disposable test database in a container.

Tests truncate mutable tables (proposals, geo_cache), so they must never
reach a shared database. Each session starts `postgres:17` in a throwaway
container, migrates it and drops it afterwards — the development database
is not even addressable from the test process.
"""

import asyncio
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from app.core.settings import Settings, settings
from app.infrastructure.persistence.factory import PersistenceFactory
from app.infrastructure.persistence.seeding import CatalogSeeder
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession
from testcontainers.postgres import PostgresContainer

TEST_DATABASE_NAME = "partner_finder_test"
TEST_DB_USER = "postgres"
TEST_DB_PASSWORD = "postgres"  # noqa: S105 — disposable container credentials
TEST_PG_IMAGE = "postgres:17"
ALEMBIC_INI_PATH = Path(__file__).resolve().parents[2] / "alembic.ini"

# Mutable tables; the catalog (niches/fits/mechanics) is seeded once per session.
MUTABLE_TABLES = (
    "proposals",
    "telegram_subscriptions",
    "niche_colocations",
    "niche_pois",
)


@pytest.fixture(scope="session")
def postgres_container() -> Iterator[PostgresContainer]:
    """Start a disposable PostgreSQL container for the whole session.

    Yields:
        Running `PostgresContainer`.

    Raises:
        pytest.skip.Exception: Docker is unavailable — persistence tests are
            skipped instead of falling back to a shared database.
    """
    try:
        container = PostgresContainer(
            TEST_PG_IMAGE,
            username=TEST_DB_USER,
            password=TEST_DB_PASSWORD,
            dbname=TEST_DATABASE_NAME,
        )
        container.start()
    except Exception as exc:  # noqa: BLE001 — any Docker failure means "skip"
        pytest.skip(f"Docker is unavailable for the test database: {exc}")
    yield container
    container.stop()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def migrated_test_settings(
    postgres_container: PostgresContainer,
) -> Settings:
    """Migrate the container database and return settings pointing at it.

    Args:
        postgres_container: Running disposable PostgreSQL container.

    Returns:
        Settings copy whose connection fields target the container.
    """
    config = settings.model_copy(
        update={
            "DB_HOST": postgres_container.get_container_host_ip(),
            "DB_PORT": int(postgres_container.get_exposed_port(5432)),
            "DB_NAME": TEST_DATABASE_NAME,
            "DB_USER": TEST_DB_USER,
            "DB_PASSWORD": TEST_DB_PASSWORD,
        }
    )
    alembic_config = Config(str(ALEMBIC_INI_PATH))
    alembic_config.set_main_option("sqlalchemy.url", config.database_url)
    await asyncio.to_thread(command.upgrade, alembic_config, "head")
    return config


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def test_engine(migrated_test_settings: Settings) -> AsyncIterator[AsyncEngine]:
    """Provide one session-scoped async engine over the container database.

    Args:
        migrated_test_settings: Settings pointing at the container.

    Yields:
        `AsyncEngine` bound to the migrated test database.
    """
    persistence = PersistenceFactory(migrated_test_settings)
    yield persistence.engine
    await persistence.close()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def seeded_catalog(test_engine: AsyncEngine) -> None:
    """Fill the catalog once per session; the seeder is idempotent.

    Args:
        test_engine: Engine over the migrated test database.
    """
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        await CatalogSeeder(session).seed_if_empty()


@pytest_asyncio.fixture(autouse=True)
async def clean_mutable_tables(
    test_engine: AsyncEngine,
    migrated_test_settings: Settings,
    seeded_catalog: None,
) -> AsyncIterator[None]:
    """Isolate each test from leftover and newly committed rows.

    The name guard is defence in depth: the container database is disposable,
    but the fixture still refuses to truncate anything not named `*_test`.

    Args:
        test_engine: Engine over the migrated test database.
        migrated_test_settings: Settings of the container database.
        seeded_catalog: Ordering dependency — catalog first, cleanup after.

    Yields:
        Control for the test body, with a cleanup pass afterwards.
    """
    del seeded_catalog  # ordering dependency only: catalog first, cleanup after
    if not migrated_test_settings.DB_NAME.endswith("_test"):
        pytest.skip("refusing to truncate a non-test database")
    await _clear(test_engine)
    yield
    await _clear(test_engine)


async def _clear(engine: AsyncEngine) -> None:
    """Truncate the mutable tables in one committed transaction.

    Args:
        engine: Engine over the disposable test database.
    """
    async with engine.begin() as connection:
        await connection.execute(
            text(f"TRUNCATE {', '.join(MUTABLE_TABLES)} CASCADE")
        )
