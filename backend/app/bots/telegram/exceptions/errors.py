"""Bot-layer error types."""


class BotConfigurationError(Exception):
    """The bot cannot start — the token is missing or empty."""


class BotUsageError(Exception):
    """User-fixable input problem — rendered back to the chat as-is."""


class StaleCallbackError(BotUsageError):
    """Callback payload the bot no longer recognises (old buttons)."""

    def __init__(self) -> None:
        """Build the fixed stale-button message."""
        super().__init__("Не удалось обработать кнопку — сообщение устарело")
