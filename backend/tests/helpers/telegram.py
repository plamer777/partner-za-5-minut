"""Scripted Bot API transports for sender tests.

Doubles live on the system boundary: a MockTransport handler answers the
exact Bot API calls the sender emits, so tests cover request shape and
failure modes without the network or a real token.
"""

import httpx
from app.core.settings import Settings
from app.infrastructure.telegram.sender import TelegramSender


def telegram_sender(handler, token: str | None) -> TelegramSender:
    """Build a TelegramSender over a scripted transport.

    Args:
        handler: MockTransport handler deciding every reply.
        token: Bot token value; None builds the unconfigured sender.

    Returns:
        Sender that never touches the network.
    """
    config = Settings(TELEGRAM_BOT_TOKEN=token)
    http = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), timeout=5.0
    )
    return TelegramSender(config, http)
