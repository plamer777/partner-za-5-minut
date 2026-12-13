"""Telegram delivery boundary errors."""


class TelegramSendError(Exception):
    """sendMessage failed for one chat — network or API rejection."""

    def __init__(self, chat_id: int, cause: Exception) -> None:
        """Build the error with the target chat and the original cause.

        Args:
            chat_id: Chat the message could not reach.
            cause: Original httpx error.
        """
        super().__init__(f"telegram send to {chat_id} failed: {cause}")
        self.chat_id = chat_id
        self.cause = cause
