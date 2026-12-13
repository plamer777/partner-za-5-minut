"""Native Telegram command menu configuration."""

import logging

from telebot.apihelper import ApiTelegramException
from telebot.async_telebot import AsyncTeleBot
from telebot.types import BotCommand, MenuButtonCommands

logger = logging.getLogger(__name__)


async def configure_menu(bot: AsyncTeleBot) -> None:
    """Publish bot commands and switch the chat menu to the command list.

    The menu is a UX enhancement, not a functional dependency: if Telegram
    rejects the menu update, the bot still polls and handles commands.

    Args:
        bot: Started bot instance.
    """
    commands = [
        BotCommand("start", "Начать"),
        BotCommand("track", "Отслеживать карточку по коду"),
        BotCommand("list", "Мои карточки"),
        BotCommand("untrack", "Перестать отслеживать"),
        BotCommand("help", "Помощь"),
    ]

    try:
        await bot.set_my_commands(commands)
        await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    except ApiTelegramException as error:
        logger.warning("failed to configure telegram command menu: %s", error.description)
