"""Outbound Bot API calls — the API pushes events without a running bot."""

import httpx

from app.core.settings import Settings
from app.infrastructure.telegram.exceptions import TelegramSendError


class TelegramSender:
    """Delivers messages to subscribed chats via Bot API sendMessage."""

    def __init__(
        self, config: Settings, http_client: httpx.AsyncClient | None = None
    ) -> None:
        """Bind the bot token and the HTTP client.

        Args:
            config: Settings carrying token, API base and timeout; without
                a token every send becomes a no-op — the API never breaks
                on a missing bot.
            http_client: Pre-built client (test doubles inject transports);
                None creates the real one.
        """
        self._config = config
        token = config.TELEGRAM_BOT_TOKEN
        self._base_url = (
            f"{config.TELEGRAM_API_BASE}/bot{token.get_secret_value()}"
            if token is not None
            else None
        )
        self._send_url = f"{self._base_url}/sendMessage" if self._base_url else None
        self._http = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(config.TELEGRAM_SEND_TIMEOUT_SECONDS, connect=10.0)
        )

    async def send(self, chat_id: int, text: str) -> None:
        """Deliver one HTML message to a chat.

        Args:
            chat_id: Telegram chat to message.
            text: HTML body (Bot API parse_mode=HTML).

        Raises:
            TelegramSendError: The Bot API rejected the message or the
                request failed.
        """
        if self._send_url is None:
            return
        try:
            resp = await self._http.post(
                self._send_url,
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                },
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise TelegramSendError(chat_id, exc) from exc

    async def verify(self) -> bool:
        """Probe the configured token once via getMe.

        Returns:
            True when the Bot API answers getMe with ok=true; False
            without a token or on any rejection/network error — callers
            degrade to "bot unavailable" instead of breaking startup.
        """
        if self._base_url is None:
            return False
        try:
            resp = await self._http.get(f"{self._base_url}/getMe")
        except httpx.HTTPError:
            return False
        return resp.is_success and resp.json().get("ok") is True

    async def aclose(self) -> None:
        """Close the HTTP client."""
        await self._http.aclose()
