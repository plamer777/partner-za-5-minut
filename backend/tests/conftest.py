"""Root test configuration: shared fixtures and the pre-run safety check."""

import pytest

from tests.fixtures.database import (
    clean_mutable_tables,
    migrated_test_settings,
    postgres_container,
    seeded_catalog,
    test_engine,
)
from tests.fixtures.environment import isolate_developer_env
from tests.fixtures.safety import assert_no_destructive_sql

__all__ = [
    "clean_mutable_tables",
    "isolate_developer_env",
    "migrated_test_settings",
    "postgres_container",
    "seeded_catalog",
    "test_engine",
]


def pytest_sessionstart(session: pytest.Session) -> None:
    """Refuse to run tests that contain unguarded destructive SQL.

    Args:
        session: pytest session being started.
    """
    del session
    assert_no_destructive_sql()
