"""Thin event logging for Telegram handlers."""

import logging

from telebot import types

from app.bots.telegram.guards.errors import CallbackHandler, MessageHandler

logger = logging.getLogger(__name__)


def log_message(handler: MessageHandler) -> MessageHandler:
    """Log an incoming message command and chat id before handling."""

    async def wrapper(message: types.Message) -> None:
        text = (message.text or "").strip()
        command = text.split(maxsplit=1)[0] if text else "<none>"
        logger.info("telegram message: chat_id=%s command=%s", message.chat.id, command)
        await handler(message)

    return wrapper


def log_callback(handler: CallbackHandler) -> CallbackHandler:
    """Log an incoming callback payload and chat id before handling."""

    async def wrapper(call: types.CallbackQuery) -> None:
        chat_id = call.message.chat.id if call.message is not None else None
        logger.info("telegram callback: chat_id=%s data=%s", chat_id, call.data or "")
        await handler(call)

    return wrapper
