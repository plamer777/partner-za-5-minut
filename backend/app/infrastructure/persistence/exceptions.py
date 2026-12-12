"""Persistence-boundary errors: database failures, no HTTP knowledge."""

from sqlalchemy.exc import DBAPIError
from sqlmodel.ext.asyncio.session import AsyncSession


class PersistenceError(Exception):
    """The database rejected or could not finish a write.

    Attributes:
        store: Repository/table whose write failed.
        cause: Original SQLAlchemy error.
    """

    def __init__(self, store: str, cause: Exception | str | None) -> None:
        """Build the error with the failing store and cause.

        Args:
            store: Repository/table name.
            cause: Original SQLAlchemy error or its description.
        """
        super().__init__(f"{store} write failed: {cause}")
        self.store = store
        self.cause = cause


async def commit_or_raise(session: AsyncSession, store: str) -> None:
    """Commit the session, translating driver failures to PersistenceError.

    Real conflicts are resolved atomically in SQL (ON CONFLICT, guarded
    UPDATEs) — reaching here means an unexpected violation, which must
    surface as a typed error instead of a raw DBAPIError, and the
    session must roll back to stay usable.

    Args:
        session: Session carrying the write.
        store: Repository/table name for the error.

    Raises:
        PersistenceError: The commit failed.
    """
    try:
        await session.commit()
    except DBAPIError as exc:
        await session.rollback()
        raise PersistenceError(store, exc) from exc
