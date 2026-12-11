"""Shared field machinery for ORM models."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Return the current UTC timestamp for default values.

    Returns:
        Current time in UTC for `default_factory` fields.
    """
    return datetime.now(UTC)
