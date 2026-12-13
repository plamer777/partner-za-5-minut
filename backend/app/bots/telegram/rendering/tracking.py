"""HTML texts for tracking actions."""

import html

from app.core.settings import BOT_STATUS_LABELS
from app.schemas.tracking import TrackedCard


class TrackingRenderer:
    """Render subscription results and card statuses."""

    def subscribed(self, card: TrackedCard, created: bool) -> str:
        """Confirmation after a successful /start payload or /track."""
        title = html.escape(card.title)
        if not created:
            return f"Вы уже отслеживаете карточку «{title}»."
        return (
            f"✅ Подписка оформлена: «{title}».\n"
            "Пришлю уведомление при каждом просмотре и ответе партнёра."
        )

    def unknown_code(self) -> str:
        """Track code did not match any proposal."""
        return (
            "Карточка с таким кодом не найдена. Проверьте код на "
            "странице предложения — блок «Telegram-уведомления»."
        )

    def list_cards(self, cards: list[TrackedCard]) -> str:
        """Header above the per-card keyboard rows."""
        if not cards:
            return (
                "Вы пока ни на что не подписаны. Откройте свою карточку "
                "и нажмите «Подписаться в Telegram» или пришлите код."
            )
        lines = ["<b>Отслеживаемые карточки:</b>"]
        lines.extend(
            f"• {html.escape(card.title)} — "
            f"{self._status_label(card)}, просмотров: {card.views}"
            for card in cards
        )
        return "\n".join(lines)

    def status(self, card: TrackedCard) -> str:
        """Full status view for one card."""
        return (
            f"📊 <b>{html.escape(card.title)}</b>\n"
            f"Статус: {self._status_label(card)}\n"
            f"Просмотров: {card.views}"
        )

    def untracked(self, card_title: str) -> str:
        """Confirmation after unsubscribing."""
        return f"Отписал вас от «{html.escape(card_title)}». Уведомления больше не придут."

    def not_tracked(self) -> str:
        """The chat does not track this code."""
        return "Эта карточка не в ваших подписках — проверьте код."

    def track_usage(self) -> str:
        """/track without an argument."""
        return "Укажите код карточки: <code>/track КОД</code>"

    @staticmethod
    def _status_label(card: TrackedCard) -> str:
        """Status enum value → short Russian label."""
        return BOT_STATUS_LABELS.get(card.status, card.status)
