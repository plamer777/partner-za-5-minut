"""API v1 test configuration: re-exports the app-level fixtures."""

from tests.api.v1.fixtures.app import (
    fake_geo,
    fake_storage,
    http_client,
    test_container,
)

__all__ = ["fake_geo", "fake_storage", "http_client", "test_container"]
