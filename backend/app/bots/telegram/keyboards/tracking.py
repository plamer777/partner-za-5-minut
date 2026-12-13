"""Inline keyboards for tracked cards."""

from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.schemas.tracking import TrackedCard


def card_list_keyboard(cards: list[TrackedCard]) -> InlineKeyboardMarkup | None:
    """One row per card: a status button labelled with the title.

    Args:
        cards: Tracked cards of the chat.

    Returns:
        Keyboard or None for an empty list.
    """
    if not cards:
        return None
    rows = [
        [
            InlineKeyboardButton(
                text=f"📊 {card.title}",
                callback_data=f"trk:st:{card.track_code}",
            )
        ]
        for card in cards
    ]
    return InlineKeyboardMarkup(rows)


def card_keyboard(
    card: TrackedCard, share_url: str
) -> InlineKeyboardMarkup:
    """Actions under a status view: open in browser / untrack / back.

    Args:
        card: Displayed tracked card.
        share_url: Public card URL for the open button.

    Returns:
        Three-row action keyboard.
    """
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(text="🔗 Открыть в браузере", url=share_url)],
            [
                InlineKeyboardButton(
                    text="✕ Отписаться",
                    callback_data=f"trk:del:{card.track_code}",
                )
            ],
            [InlineKeyboardButton(text="← К списку", callback_data="trk:list")],
        ]
    )
