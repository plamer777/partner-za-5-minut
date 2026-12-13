"""Routing of inline callback actions."""

from app.bots.telegram.actions.commands.tracking import TrackingHandler
from app.bots.telegram.exceptions.errors import StaleCallbackError
from app.bots.telegram.parsing.callbacks import parse_tracking_callback
from app.bots.telegram.schemas.replies import BotReply


class CallbackRouter:
    """Dispatch callback data to the matching tracking action."""

    def __init__(self, tracking: TrackingHandler) -> None:
        """Store the actions used by callback buttons."""
        self._tracking = tracking

    async def handle(self, chat_id: int, data: str) -> BotReply:
        """Return the reply for one callback payload.

        Raises:
            StaleCallbackError: Payload we do not recognise.
        """
        parsed = parse_tracking_callback(data)
        if parsed is None:
            raise StaleCallbackError

        action, code = parsed
        if action == "list":
            return await self._tracking.list(chat_id)
        if action == "st":
            return await self._tracking.status(chat_id, code)
        if action == "del":
            return await self._tracking.untrack(chat_id, code)
        raise StaleCallbackError
