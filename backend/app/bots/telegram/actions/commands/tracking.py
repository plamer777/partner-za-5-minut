"""Actions for track/list/status/untrack."""

from telebot.types import InlineKeyboardMarkup

from app.bots.telegram.core.context import TrackingContext
from app.bots.telegram.keyboards.tracking import card_keyboard, card_list_keyboard
from app.bots.telegram.rendering.tracking import TrackingRenderer
from app.bots.telegram.schemas.replies import BotReply
from app.schemas.tracking import TrackedCard


class TrackingHandler:
    """Subscribe, list, show status and unsubscribe by track code."""

    def __init__(self, context: TrackingContext, renderer: TrackingRenderer) -> None:
        """Store dependencies for the tracking actions."""
        self._context = context
        self._renderer = renderer

    async def track(self, chat_id: int, code: str | None) -> BotReply:
        """Subscribe the chat to the card found by the code."""
        if code is None:
            return BotReply(text=self._renderer.track_usage())

        async with self._context.tracking() as service:
            card, created = await service.subscribe(chat_id, code)
        if card is None:
            return BotReply(text=self._renderer.unknown_code())

        return BotReply(
            text=self._renderer.subscribed(card, created),
            keyboard=self._card_keyboard(card),
        )

    async def list(self, chat_id: int) -> BotReply:
        """All cards the chat tracks with per-card status buttons."""
        async with self._context.tracking() as service:
            cards = await service.list_tracked(chat_id)
        return BotReply(
            text=self._renderer.list_cards(cards),
            keyboard=card_list_keyboard(cards),
        )

    async def status(self, chat_id: int, code: str) -> BotReply:
        """Full status of one tracked card."""
        card = await self._find_tracked(chat_id, code)
        if card is None:
            return BotReply(text=self._renderer.not_tracked())
        return BotReply(
            text=self._renderer.status(card),
            keyboard=self._card_keyboard(card),
        )

    async def untrack(self, chat_id: int, code: str | None) -> BotReply:
        """Drop the chat's subscription."""
        if code is None:
            return BotReply(text=self._renderer.track_usage())

        async with self._context.tracking() as service:
            card = await service.status(chat_id, code)
            if card is None:
                return BotReply(text=self._renderer.not_tracked())
            await service.unsubscribe(chat_id, code)

        return BotReply(text=self._renderer.untracked(card.title))

    async def _find_tracked(self, chat_id: int, code: str) -> TrackedCard | None:
        """Resolve the chat's subscription by track code."""
        async with self._context.tracking() as service:
            return await service.status(chat_id, code)

    def _card_keyboard(self, card: TrackedCard) -> InlineKeyboardMarkup:
        """Share-url action keyboard for one card."""
        share_url = self._context.links.url(
            card.proposal_id, self._context.share_base
        )
        return card_keyboard(card, share_url)
