"""Transport-neutral replies returned by bot actions."""

from pydantic import BaseModel, ConfigDict
from telebot.types import InlineKeyboardMarkup


class BotReply(BaseModel):
    """HTML text and optional inline keyboard for one Telegram message."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    text: str
    keyboard: InlineKeyboardMarkup | None = None
