"""Build and configure the Telegram bot instance."""

from telebot.async_telebot import AsyncTeleBot

from app.bots.telegram.actions.callbacks.router import CallbackRouter
from app.bots.telegram.actions.commands.navigation import NavigationHandler
from app.bots.telegram.actions.commands.tracking import TrackingHandler
from app.bots.telegram.actions.errors import ErrorResponder
from app.bots.telegram.core.container import BotContainer
from app.bots.telegram.core.context import TrackingContext
from app.bots.telegram.exceptions.errors import BotConfigurationError
from app.bots.telegram.handlers import callbacks, fallback, start, track
from app.bots.telegram.rendering.errors import ErrorRenderer
from app.bots.telegram.rendering.navigation import NavigationRenderer
from app.bots.telegram.rendering.tracking import TrackingRenderer
from app.core.settings import Settings


def create_bot(container: BotContainer, settings: Settings) -> AsyncTeleBot:
    """Create an async bot and register all handlers.

    Args:
        container: Started bot container.
        settings: Bot token and polling settings.

    Returns:
        Configured `AsyncTeleBot` instance.

    Raises:
        BotConfigurationError: The Telegram token is missing or empty.
    """
    token = settings.TELEGRAM_BOT_TOKEN
    if token is None or not token.get_secret_value().strip():
        raise BotConfigurationError

    bot = AsyncTeleBot(token.get_secret_value(), parse_mode="HTML")
    context = TrackingContext(container)
    responder = ErrorResponder(ErrorRenderer())
    navigation = NavigationHandler(NavigationRenderer())
    tracking = TrackingHandler(context, TrackingRenderer())
    router = CallbackRouter(tracking)
    fallback_handler = NavigationHandler(NavigationRenderer())

    start.register(bot, navigation, tracking, responder)
    track.register(bot, tracking, responder)
    callbacks.register(bot, router, responder)
    fallback.register(bot, fallback_handler, tracking, responder)

    return bot
