"""Factory for async engine and session construction."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.settings import Settings


class PersistenceFactory:
    """Create async engine/session objects from application settings."""

    def __init__(self, config: Settings) -> None:
        """Store settings used to construct the engine lazily.

        Args:
            config: Application settings carrying the database URL.
        """
        self._config = config
        self._engine: AsyncEngine | None = None
        self._sessions: async_sessionmaker[AsyncSession] | None = None

    @property
    def database_url(self) -> str:
        """Resolve the SQLAlchemy URL from settings.

        `Settings.database_url` already honours the `DATABASE_URL`
        override used by managed Postgres and applies the asyncpg
        driver — the factory delegates instead of reassembling a DSN.

        Returns:
            DSN in `postgresql+asyncpg://` form.
        """
        return self._config.database_url

    @property
    def engine(self) -> AsyncEngine:
        """Return the shared async engine, created on first access.

        Returns:
            `AsyncEngine` bound to the database URL from settings.
        """
        if self._engine is None:
            self._engine = create_async_engine(
                self.database_url,
                pool_pre_ping=self._config.DB_POOL_PRE_PING,
            )
        return self._engine

    @property
    def sessions(self) -> async_sessionmaker[AsyncSession]:
        """Return the session factory bound to the shared engine.

        Returns:
            `async_sessionmaker` producing SQLModel async sessions.
        """
        if self._sessions is None:
            self._sessions = async_sessionmaker(
                self.engine,
                class_=AsyncSession,
                expire_on_commit=False,
            )
        return self._sessions

    @asynccontextmanager
    async def get_session(self) -> AsyncIterator[AsyncSession]:
        """Yield one session with caller-owned transaction boundaries.

        SQLAlchemy still starts a database transaction lazily on first use.
        The caller decides when to flush, commit, or roll back; one session
        may therefore contain multiple sequential transactions. Closing the
        context releases the connection and rolls back any unfinished
        transaction.

        Yields:
            SQLModel async session without a pre-opened transaction.
        """
        async with self.sessions() as session:
            yield session

    async def close(self) -> None:
        """Dispose the engine and release pooled connections."""
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._sessions = None
