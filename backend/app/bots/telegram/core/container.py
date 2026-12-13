"""Composition root for the Telegram bot process."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.log_filters import install_secret_redaction
from app.core.settings import Settings
from app.infrastructure.persistence.repositories.tracking import (
    TrackingRepository,
)
from app.services.resolvers.link_resolver import LinkResolver
from app.services.tracking_service import TrackingService


class BotContainer:
    """Owns the database engine and the read paths the bot needs."""

    def __init__(self, config: Settings) -> None:
        """Create loop-bound engine, session factory and link resolver.

        Args:
            config: Application settings shared with the API process.
        """
        self.settings = config
        install_secret_redaction()
        self.engine = create_async_engine(
            config.database_url, pool_pre_ping=config.DB_POOL_PRE_PING
        )
        self._session_factory = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )
        self.links = LinkResolver(
            config.PUBLIC_BASE_URL, config.TELEGRAM_BOT_USERNAME
        )
        # Base for url-buttons: the API origin a phone can actually open —
        # PUBLIC_BASE_URL wins, else the LAN address with the API port.
        self.share_base = self.links.base(
            config.PUBLIC_BASE_URL or f"http://localhost:{config.API_PORT}"
        )

    @asynccontextmanager
    async def tracking(self) -> AsyncIterator[TrackingService]:
        """Yield a session-bound tracking use case, closing on exit.

        Yields:
            Ready TrackingService.
        """
        async with self._session_factory() as session:
            yield TrackingService(TrackingRepository(session))

    async def aclose(self) -> None:
        """Dispose the engine."""
        await self.engine.dispose()
