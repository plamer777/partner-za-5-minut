"""Sending helpers for thin Telegram event handlers."""

from telebot.async_telebot import AsyncTeleBot

from app.bots.telegram.schemas.replies import BotReply


async def send_reply(bot: AsyncTeleBot, chat_id: int, reply: BotReply) -> None:
    """Send a transport-neutral action reply as HTML."""
    await bot.send_message(
        chat_id,
        reply.text,
        parse_mode="HTML",
        reply_markup=reply.keyboard,
    )
