"""Tracking-layer wiring helpers for tests."""

from app.infrastructure.persistence.repositories.tracking import (
    TrackingRepository,
)
from app.services.notifying.proposal_notifier import ProposalNotifier
from app.services.tracking_service import TrackingService
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from tests.helpers.doubles import FakeTelegramSender

CHAT_A, CHAT_B = 420001, 420002


def tracking_service(session: AsyncSession) -> TrackingService:
    """Wire the subscription use case over a real session.

    Args:
        session: Open test session.

    Returns:
        Ready tracking use case.
    """
    return TrackingService(TrackingRepository(session))


def proposal_notifier(
    session: AsyncSession, sender: FakeTelegramSender
) -> ProposalNotifier:
    """Wire the event notifier over a real session and a fake sender.

    Args:
        session: Open test session.
        sender: Capturing boundary double.

    Returns:
        Ready notifier.
    """
    return ProposalNotifier(TrackingRepository(session), sender)


def session_factory(test_engine) -> async_sessionmaker:
    """Open-session factory bound to the test engine.

    Args:
        test_engine: Testcontainers engine fixture.

    Returns:
        async_sessionmaker producing AsyncSession.
    """
    return async_sessionmaker(test_engine, class_=AsyncSession)
