"""TelegramSender.verify: the startup probe decides bot availability."""

import httpx

from tests.helpers.telegram import telegram_sender


async def test_verify_without_token_is_false() -> None:
    """No token means no getMe call at all."""
    assert await telegram_sender(None, None).verify() is False


async def test_verify_ok_true_passes() -> None:
    """getMe ok=true marks the bot reachable."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/bot123456:secret/getMe"
        return httpx.Response(200, json={"ok": True, "result": {"id": 1}})

    assert await telegram_sender(handler, "123456:secret").verify() is True


async def test_verify_rejected_token_is_false() -> None:
    """A deleted/frozen bot answers 401 — the probe fails."""
    sender = telegram_sender(
        lambda _r: httpx.Response(401, json={"ok": False}), "123456:secret"
    )
    assert await sender.verify() is False


async def test_verify_network_error_is_false() -> None:
    """Transport failure degrades to unavailable, never raises."""

    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    assert await telegram_sender(handler, "123456:secret").verify() is False


async def test_verify_ok_false_body_is_false() -> None:
    """A 200 with ok=false still counts as unavailable."""
    sender = telegram_sender(
        lambda _r: httpx.Response(200, json={"ok": False}), "123456:secret"
    )
    assert await sender.verify() is False
