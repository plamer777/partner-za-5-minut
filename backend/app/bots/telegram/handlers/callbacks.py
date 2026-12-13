"""Thin inline callback event handler."""

from telebot import types
from telebot.async_telebot import AsyncTeleBot

from app.bots.telegram.actions.callbacks.router import CallbackRouter
from app.bots.telegram.actions.errors import ErrorResponder
from app.bots.telegram.core.transport import send_reply
from app.bots.telegram.guards.errors import guard_callback
from app.bots.telegram.guards.observability import log_callback


def register(
    bot: AsyncTeleBot,
    router: CallbackRouter,
    responder: ErrorResponder,
) -> None:
    """Register the callback dispatcher."""
    guard = guard_callback(bot, responder)

    @bot.callback_query_handler(func=lambda _call: True)
    @log_callback
    @guard
    async def callback(call: types.CallbackQuery) -> None:
        await bot.answer_callback_query(call.id)
        if call.message is None:
            return
        await send_reply(
            bot,
            call.message.chat.id,
            await router.handle(call.message.chat.id, call.data or ""),
        )
