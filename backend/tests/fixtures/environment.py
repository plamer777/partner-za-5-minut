"""Keep tests independent of the developer's environment.

The real `.env` carries ports and credentials of the dev machine; nothing
in tests should silently re-read it.
"""

import pytest

from app.core.settings import Settings


@pytest.fixture(scope="session", autouse=True)
def isolate_developer_env() -> None:
    """Stop new `Settings()` instances from re-reading the developer `.env`."""
    Settings.model_config["env_file"] = None
