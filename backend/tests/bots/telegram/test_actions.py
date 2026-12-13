"""Tracking actions: track/list/status/untrack via BotReply."""

import pytest
from tests.bots.telegram.helpers.builders import tracked_card
from tests.bots.telegram.helpers.doubles import FakeTrackingService
from tests.bots.telegram.helpers.factories import CHAT_ID, tracking_handler

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_track_without_code_shows_usage():
    reply = await tracking_handler(FakeTrackingService()).track(CHAT_ID, None)
    assert "/track" in reply.text


async def test_track_unknown_code_reports_not_found():
    reply = await tracking_handler(FakeTrackingService()).track(CHAT_ID, "nope99")
    assert "не найдена" in reply.text
    assert reply.keyboard is None


async def test_track_subscribes_and_confirms():
    service = FakeTrackingService()
    service.cards["tc01"] = tracked_card(track_code="tc01")

    reply = await tracking_handler(service).track(CHAT_ID, "tc01")

    assert "Подписка оформлена" in reply.text
    assert "Салон" in reply.text
    assert service.subscribed == [(CHAT_ID, "tc01")]
    assert reply.keyboard is not None


async def test_track_repeat_reports_already_tracking():
    service = FakeTrackingService()
    service.cards["tc01"] = tracked_card(track_code="tc01")
    handler = tracking_handler(service)
    await handler.track(CHAT_ID, "tc01")

    reply = await handler.track(CHAT_ID, "tc01")
    assert "уже отслеживаете" in reply.text


async def test_list_empty_invites_subscribing():
    reply = await tracking_handler(FakeTrackingService()).list(CHAT_ID)
    assert "ни на что не подписаны" in reply.text
    assert reply.keyboard is None


async def test_list_shows_cards_with_buttons():
    service = FakeTrackingService()
    service.cards["tc01"] = tracked_card(track_code="tc01", views=7)
    service.subscribed.append((CHAT_ID, "tc01"))

    reply = await tracking_handler(service).list(CHAT_ID)

    assert "просмотров: 7" in reply.text
    assert reply.keyboard is not None


async def test_status_tracked_card():
    service = FakeTrackingService()
    service.cards["tc01"] = tracked_card(track_code="tc01")
    service.subscribed.append((CHAT_ID, "tc01"))

    reply = await tracking_handler(service).status(CHAT_ID, "tc01")

    assert "ожидает ответа" in reply.text
    assert reply.keyboard is not None


async def test_status_foreign_card_is_rejected():
    service = FakeTrackingService()
    service.cards["tc01"] = tracked_card(track_code="tc01")

    reply = await tracking_handler(service).status(CHAT_ID, "tc01")
    assert "не в ваших подписках" in reply.text


async def test_untrack_drops_subscription():
    service = FakeTrackingService()
    service.cards["tc01"] = tracked_card(track_code="tc01")
    service.subscribed.append((CHAT_ID, "tc01"))

    reply = await tracking_handler(service).untrack(CHAT_ID, "tc01")

    assert "Отписал" in reply.text
    assert service.unsubscribed == [(CHAT_ID, "tc01")]


async def test_untrack_foreign_code_is_rejected():
    reply = await tracking_handler(FakeTrackingService()).untrack(CHAT_ID, "tc01")
    assert "не в ваших подписках" in reply.text
