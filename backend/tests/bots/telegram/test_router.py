"""Callback router: dispatch and stale payloads."""

import pytest
from app.bots.telegram.exceptions.errors import StaleCallbackError
from tests.bots.telegram.helpers.builders import tracked_card
from tests.bots.telegram.helpers.doubles import FakeTrackingService
from tests.bots.telegram.helpers.factories import CHAT_ID, callback_router

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_router_status_callback():
    service = FakeTrackingService()
    service.cards["tc01"] = tracked_card(track_code="tc01")
    service.subscribed.append((CHAT_ID, "tc01"))

    reply = await callback_router(service).handle(CHAT_ID, "trk:st:tc01")
    assert "ожидает ответа" in reply.text


async def test_router_del_callback_untracks():
    service = FakeTrackingService()
    service.cards["tc01"] = tracked_card(track_code="tc01")
    service.subscribed.append((CHAT_ID, "tc01"))

    reply = await callback_router(service).handle(CHAT_ID, "trk:del:tc01")
    assert "Отписал" in reply.text


async def test_router_list_callback():
    reply = await callback_router(FakeTrackingService()).handle(
        CHAT_ID, "trk:list"
    )
    assert "ни на что не подписаны" in reply.text


async def test_router_rejects_stale_payloads():
    router = callback_router(FakeTrackingService())
    with pytest.raises(StaleCallbackError):
        await router.handle(CHAT_ID, "foreign:thing")
    with pytest.raises(StaleCallbackError):
        await router.handle(CHAT_ID, "trk:nope:x")
