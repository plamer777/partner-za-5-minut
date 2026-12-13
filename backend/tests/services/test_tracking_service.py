"""Tracking service: subscriptions, card lookups, event notifications."""

import pytest
from app.domain.proposal_status import ProposalStatus
from app.infrastructure.persistence.repositories import CatalogRepository

from tests.helpers.doubles import FakeTelegramSender
from tests.helpers.persistence import make_proposal
from tests.helpers.tracking import (
    CHAT_A,
    CHAT_B,
    proposal_notifier,
    session_factory,
    tracking_service,
)

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_subscribe_binds_chat_and_lists_card(test_engine):
    """A valid track code links the chat to the proposal."""
    factory = session_factory(test_engine)
    async with factory() as session:
        proposal = await make_proposal(session, track_code="sub-0001")
        card, created = await tracking_service(session).subscribe(CHAT_A, "sub-0001")

        assert created is True
        assert card is not None
        assert card.proposal_id == proposal.id
        assert "Кофейня" in card.title

        tracked = await tracking_service(session).list_tracked(CHAT_A)
        assert [c.proposal_id for c in tracked] == [proposal.id]


async def test_subscribe_unknown_code_returns_no_card(test_engine):
    """An unknown code must not create a subscription."""
    factory = session_factory(test_engine)
    async with factory() as session:
        card, created = await tracking_service(session).subscribe(
            CHAT_A, "no-such-code"
        )

        assert card is None
        assert created is False
        assert await tracking_service(session).list_tracked(CHAT_A) == []


async def test_resubscribe_is_idempotent(test_engine):
    """A repeated deep-link tap stays a no-op — one subscription row."""
    factory = session_factory(test_engine)
    async with factory() as session:
        proposal = await make_proposal(session)
        code = proposal.track_code
        service = tracking_service(session)

        _, first = await service.subscribe(CHAT_A, code)
        _, second = await service.subscribe(CHAT_A, code)

        assert first is True
        assert second is False
        assert len(await service.list_tracked(CHAT_A)) == 1


async def test_unsubscribe_removes_only_that_chat(test_engine):
    """Untracking drops the caller's row, not other subscribers'."""
    factory = session_factory(test_engine)
    async with factory() as session:
        proposal = await make_proposal(session)
        code = proposal.track_code
        service = tracking_service(session)
        await service.subscribe(CHAT_A, code)
        await service.subscribe(CHAT_B, code)

        removed = await service.unsubscribe(CHAT_A, code)
        removed_again = await service.unsubscribe(CHAT_A, code)

        assert removed is True
        assert removed_again is False
        assert await service.list_tracked(CHAT_A) == []
        assert len(await service.list_tracked(CHAT_B)) == 1


async def test_notify_view_reaches_only_subscribed_chats(test_engine):
    """The broadcast goes to subscribers, not to unrelated chats."""
    sender = FakeTelegramSender()
    factory = session_factory(test_engine)
    async with factory() as session:
        proposal = await make_proposal(session)
        code = proposal.track_code
        await tracking_service(session).subscribe(CHAT_A, code)

        catalog = CatalogRepository(session)
        from_niche = await catalog.find_niche("salon")
        to_niche = await catalog.find_niche("coffee")
        await proposal_notifier(session, sender).notify_view(
            proposal, from_niche, to_niche
        )

        assert [chat_id for chat_id, _ in sender.sent] == [CHAT_A]
        assert "Новый просмотр" in sender.sent[0][1]
        assert "→" in sender.sent[0][1]


async def test_notify_response_announces_the_verdict(test_engine):
    """The response event names the partner's decision."""
    sender = FakeTelegramSender()
    factory = session_factory(test_engine)
    async with factory() as session:
        proposal = await make_proposal(session)
        code = proposal.track_code
        await tracking_service(session).subscribe(CHAT_A, code)

        catalog = CatalogRepository(session)
        from_niche = await catalog.find_niche("salon")
        to_niche = await catalog.find_niche("coffee")
        await proposal_notifier(session, sender).notify_response(
            proposal, from_niche, to_niche, ProposalStatus.ACCEPTED
        )

        assert "принял предложение" in sender.sent[0][1]


async def test_notify_never_raises_on_sender_failure(test_engine):
    """A dead Telegram API must not break the request producing the event."""
    sender = FakeTelegramSender()
    sender.fail = True
    factory = session_factory(test_engine)
    async with factory() as session:
        proposal = await make_proposal(session)
        code = proposal.track_code
        await tracking_service(session).subscribe(CHAT_A, code)

        catalog = CatalogRepository(session)
        from_niche = await catalog.find_niche("salon")
        to_niche = await catalog.find_niche("coffee")
        await proposal_notifier(session, sender).notify_view(
            proposal, from_niche, to_niche
        )

        assert sender.sent == []
