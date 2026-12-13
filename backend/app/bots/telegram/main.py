"""Telegram bot entrypoint and process lifecycle."""

import asyncio
import logging
import time

from telebot.apihelper import ApiTelegramException

from app.bots.telegram.core.bot_factory import create_bot
from app.bots.telegram.core.container import BotContainer
from app.bots.telegram.core.menu import configure_menu
from app.core.log_filters import install_secret_redaction
from app.core.settings import Settings, settings

logger = logging.getLogger(__name__)


async def run_bot(config: Settings | None = None) -> int:
    """Run polling until shutdown and return the process exit code.

    Args:
        config: Optional settings override for tests.

    Returns:
        `0` when stopped cleanly, `2` for a missing/invalid token.
    """
    config = config or settings
    token = config.TELEGRAM_BOT_TOKEN
    if token is None or not token.get_secret_value().strip():
        logger.error("TELEGRAM_BOT_TOKEN is not set; telegram bot cannot start")
        return 2

    container = BotContainer(config)
    bot = create_bot(container, config)

    try:
        await bot.get_me()
        await configure_menu(bot)
        await bot.infinity_polling(
            timeout=config.TELEGRAM_POLLING_TIMEOUT_SECONDS,
            allowed_updates=["message", "callback_query"],
        )
    except ApiTelegramException as error:
        if error.error_code in (401, 404):
            logger.warning("telegram bot token is invalid: %s", error.description)
            return 2
        raise
    finally:
        try:
            await bot.close_session()
        finally:
            await container.aclose()

    return 0


def main() -> None:
    """Configure logging and run the bot with bounded startup retries."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    install_secret_redaction()

    for attempt in range(1, settings.TELEGRAM_STARTUP_ATTEMPTS + 1):
        try:
            exit_code = asyncio.run(run_bot(settings))
        except Exception:
            logger.exception("telegram bot startup attempt %d failed", attempt)
            exit_code = 1

        if exit_code == 0:
            return
        if exit_code == 2:
            raise SystemExit(2)

        if attempt < settings.TELEGRAM_STARTUP_ATTEMPTS:
            logger.warning(
                "telegram bot startup retry %d/%d in %.1fs",
                attempt + 1,
                settings.TELEGRAM_STARTUP_ATTEMPTS,
                settings.TELEGRAM_STARTUP_RETRY_DELAY_SECONDS,
            )
            time.sleep(settings.TELEGRAM_STARTUP_RETRY_DELAY_SECONDS)

    raise SystemExit(1)


if __name__ == "__main__":
    main()
