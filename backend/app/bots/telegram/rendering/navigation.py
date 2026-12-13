"""Static navigation texts: greeting and help."""


class NavigationRenderer:
    """Render /start and /help replies."""

    def start(self) -> str:
        """Greeting with the subscribe path."""
        return (
            "🔔 <b>Партнёр за 5 минут</b>\n\n"
            "Я присылаю уведомления по вашим карточкам предложений: "
            "новые просмотры и ответы партнёров.\n\n"
            "Чтобы подписаться, нажмите «Подписаться в Telegram» на "
            "странице карточки или пришлите код: <code>/track КОД</code>"
        )

    def help(self) -> str:
        """Command reference."""
        return (
            "<b>Команды</b>\n"
            "/track &lt;код&gt; — подписаться на карточку\n"
            "/list — мои отслеживаемые карточки\n"
            "/untrack &lt;код&gt; — перестать отслеживать\n"
            "/help — эта справка\n\n"
            "Код карточки — на её странице, в блоке «Telegram-уведомления»."
        )

    def fallback_hint(self) -> str:
        """Hint for free text that is not a track code."""
        return (
            "Пришлите код карточки или команду — например "
            "<code>/track КОД</code>. Список команд: /help"
        )
