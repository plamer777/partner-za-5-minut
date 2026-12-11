"""Сборка текста предложения партнёру из шаблона механики и вводов мастера."""

from app.infrastructure.persistence.models import Mechanic, Niche

DEFAULT_PITCH_TEMPLATE = (
    "Здравствуйте! Я {author}, у меня {from_niche} по соседству с вами. "
    "Наши клиенты — одна аудитория, и я хочу предложить простую механику "
    "взаимных рекомендаций: {offer}. "
    "Для вас это бесплатный канал новых клиентов, для нас — тоже. "
    "Могу показать детали за 10 минут — подскажите, когда удобно?"
)


class PitchRenderer:
    """Рендерит текст питча подстановкой контекста в шаблон."""

    def render(
        self,
        template: str,
        *,
        from_niche: Niche,
        to_niche: Niche,
        mechanic: Mechanic,
        to_business_name: str | None,
        author_name: str | None,
        offer_text: str,
    ) -> str:
        """Render the pitch text for a proposal.

        Args:
            template: Шаблон механики с плейсхолдерами; пустой → дефолтный.
            from_niche: Ниша автора предложения.
            to_niche: Ниша партнёра.
            mechanic: Выбранная механика (даёт оффер по умолчанию).
            to_business_name: Имя реального бизнеса-адресата, если выбран.
            author_name: Как подписывается автор.
            offer_text: Условия оффера от пользователя; пустой → дефолт механики.

        Returns:
            Готовый текст предложения для отправки партнёру.
        """
        offer = offer_text.strip() or mechanic.default_offer
        addressee = to_business_name or to_niche.name

        return (template or DEFAULT_PITCH_TEMPLATE).format(
            from_niche=from_niche.name.lower(),
            to_niche=to_niche.name.lower(),
            to_business=addressee,
            author=author_name or "владелец бизнеса",
            offer=offer,
        ).strip()
