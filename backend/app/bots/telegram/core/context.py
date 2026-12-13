"""Dependencies shared by Telegram handlers."""

from contextlib import AbstractAsyncContextManager

from app.bots.telegram.core.container import BotContainer
from app.services.resolvers.link_resolver import LinkResolver
from app.services.tracking_service import TrackingService


class TrackingContext:
    """Handler dependencies: tracking scope and public link helpers."""

    def __init__(self, container: BotContainer) -> None:
        """Store the container-backed factories.

        Args:
            container: Started bot container.
        """
        self._container = container
        self.links: LinkResolver = container.links
        self.share_base: str = container.share_base

    def tracking(self) -> AbstractAsyncContextManager[TrackingService]:
        """Open a session-bound tracking use case.

        Returns:
            Async context manager yielding TrackingService.
        """
        return self._container.tracking()
