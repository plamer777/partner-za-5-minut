"""Fallback: bare text that looks like a track code subscribes."""

from telebot import types
from telebot.async_telebot import AsyncTeleBot

from app.bots.telegram.actions.commands.navigation import NavigationHandler
from app.bots.telegram.actions.commands.tracking import TrackingHandler
from app.bots.telegram.actions.errors import ErrorResponder
from app.bots.telegram.core.transport import send_reply
from app.bots.telegram.guards.errors import guard_message
from app.bots.telegram.guards.observability import log_message
from app.bots.telegram.parsing.commands import parse_track_code


def register(
    bot: AsyncTeleBot,
    navigation: NavigationHandler,
    tracking: TrackingHandler,
    responder: ErrorResponder,
) -> None:
    """Register the last-resort text handler."""
    guard = guard_message(bot, responder)

    @bot.message_handler(func=lambda _message: True, content_types=["text"])
    @log_message
    @guard
    async def text_fallback(message: types.Message) -> None:
        code = parse_track_code([(message.text or "").strip()])
        if code is not None:
            await send_reply(
                bot,
                message.chat.id,
                await tracking.track(message.chat.id, code),
            )
            return
        await send_reply(bot, message.chat.id, navigation.fallback_hint())
