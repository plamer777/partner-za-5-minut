"""Error mapping for bot actions."""

import logging

from app.bots.telegram.exceptions.errors import BotUsageError
from app.bots.telegram.rendering.errors import ErrorRenderer

logger = logging.getLogger(__name__)


class ErrorResponder:
    """Convert action failures into safe user-facing text."""

    def __init__(self, renderer: ErrorRenderer) -> None:
        """Store the error renderer."""
        self._renderer = renderer

    def describe(self, error: Exception) -> str:
        """Return a user-facing message for known or unexpected errors."""
        if isinstance(error, BotUsageError):
            return self._renderer.render(str(error))
        logger.error("unexpected telegram bot error", exc_info=error)
        return self._renderer.render_unavailable()
