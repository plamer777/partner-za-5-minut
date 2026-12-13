"""Action for /start and /help."""

from app.bots.telegram.rendering.navigation import NavigationRenderer
from app.bots.telegram.schemas.replies import BotReply


class NavigationHandler:
    """Render greeting, help and the free-text hint."""

    def __init__(self, renderer: NavigationRenderer) -> None:
        """Store the renderer."""
        self._renderer = renderer

    def start(self) -> BotReply:
        """Greeting reply."""
        return BotReply(text=self._renderer.start())

    def help(self) -> BotReply:
        """Help reply."""
        return BotReply(text=self._renderer.help())

    def fallback_hint(self) -> BotReply:
        """Hint reply for free text that is not a code."""
        return BotReply(text=self._renderer.fallback_hint())
