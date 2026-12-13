"""Thin track/list/untrack event handlers."""

from telebot import types
from telebot.async_telebot import AsyncTeleBot

from app.bots.telegram.actions.commands.tracking import TrackingHandler
from app.bots.telegram.actions.errors import ErrorResponder
from app.bots.telegram.core.transport import send_reply
from app.bots.telegram.guards.errors import guard_message
from app.bots.telegram.guards.observability import log_message
from app.bots.telegram.parsing.commands import parse_track_code, split_command


def register(
    bot: AsyncTeleBot,
    tracking: TrackingHandler,
    responder: ErrorResponder,
) -> None:
    """Register subscription commands."""
    guard = guard_message(bot, responder)

    @bot.message_handler(commands=["track"])
    @log_message
    @guard
    async def track_command(message: types.Message) -> None:
        _, args = split_command(message.text or "")
        await send_reply(
            bot,
            message.chat.id,
            await tracking.track(message.chat.id, parse_track_code(args)),
        )

    @bot.message_handler(commands=["list"])
    @log_message
    @guard
    async def list_command(message: types.Message) -> None:
        await send_reply(bot, message.chat.id, await tracking.list(message.chat.id))

    @bot.message_handler(commands=["untrack"])
    @log_message
    @guard
    async def untrack_command(message: types.Message) -> None:
        _, args = split_command(message.text or "")
        await send_reply(
            bot,
            message.chat.id,
            await tracking.untrack(message.chat.id, parse_track_code(args)),
        )
