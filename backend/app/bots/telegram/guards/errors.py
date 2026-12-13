"""Error boundary and guards for Telegram event handlers."""

import logging
from collections.abc import Awaitable, Callable

from telebot import types
from telebot.async_telebot import AsyncTeleBot

from app.bots.telegram.actions.errors import ErrorResponder

logger = logging.getLogger(__name__)

type MessageHandler = Callable[[types.Message], Awaitable[None]]
type CallbackHandler = Callable[[types.CallbackQuery], Awaitable[None]]


def guard_message(
    bot: AsyncTeleBot,
    responder: ErrorResponder,
) -> Callable[[MessageHandler], MessageHandler]:
    """Wrap a message handler so every failure produces a user response."""

    def decorator(handler: MessageHandler) -> MessageHandler:
        async def wrapper(message: types.Message) -> None:
            try:
                await handler(message)
            except Exception as error:  # noqa: BLE001 - handler boundary
                await bot.send_message(
                    message.chat.id,
                    responder.describe(error),
                    parse_mode="HTML",
                )

        return wrapper

    return decorator


def guard_callback(
    bot: AsyncTeleBot,
    responder: ErrorResponder,
) -> Callable[[CallbackHandler], CallbackHandler]:
    """Wrap a callback handler so every failure is acknowledged."""

    def decorator(handler: CallbackHandler) -> CallbackHandler:
        async def wrapper(call: types.CallbackQuery) -> None:
            try:
                await handler(call)
            except Exception as error:  # noqa: BLE001 - callback boundary
                text = responder.describe(error)
                if call.message is not None:
                    await bot.send_message(call.message.chat.id, text, parse_mode="HTML")
                await bot.answer_callback_query(call.id, text="Ошибка. Попробуйте ещё раз.")

        return wrapper

    return decorator
