"""Repository over telegram_subscriptions and tracked proposals."""

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.infrastructure.persistence.exceptions import commit_or_raise
from app.infrastructure.persistence.models import (
    Niche,
    Proposal,
    TelegramSubscription,
)
from app.schemas.tracking import TrackedCard


class TrackingRepository:
    """Persistence of Telegram notification subscriptions."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Open async session of the request/operation.
        """
        self._session = session

    async def proposal_by_track_code(self, code: str) -> Proposal | None:
        """Find a proposal by its read-level track code.

        Args:
            code: Short code printed on the creator's card.

        Returns:
            Proposal or None.
        """
        result = await self._session.exec(
            select(Proposal).where(Proposal.track_code == code)
        )
        return result.first()

    async def add_subscription(self, proposal_id: str, chat_id: int) -> bool:
        """Insert the (proposal, chat) pair when absent.

        `ON CONFLICT DO NOTHING` makes a repeated deep-link tap a no-op —
        the idempotency race resolves in the database.

        Args:
            proposal_id: Tracked proposal id.
            chat_id: Telegram chat to notify.

        Returns:
            True when a new subscription row was inserted.
        """
        result = await self._session.exec(
            pg_insert(TelegramSubscription)
            .values(proposal_id=proposal_id, chat_id=chat_id)
            .on_conflict_do_nothing(
                index_elements=["proposal_id", "chat_id"]
            )
            .returning(TelegramSubscription.id)
        )
        await commit_or_raise(self._session, "TelegramSubscription")
        return result.first() is not None

    async def chat_ids_for(self, proposal_id: str) -> list[int]:
        """List all chats subscribed to one proposal.

        Args:
            proposal_id: Tracked proposal id.

        Returns:
            Chat ids (may be empty).
        """
        result = await self._session.exec(
            select(TelegramSubscription.chat_id).where(
                TelegramSubscription.proposal_id == proposal_id
            )
        )
        return list(result.all())

    async def list_for_chat(self, chat_id: int) -> list[TrackedCard]:
        """All proposals the chat tracks, newest subscription first.

        Args:
            chat_id: Telegram chat asking for its list.

        Returns:
            Tracked cards (may be empty).
        """
        result = await self._session.exec(
            self._cards_select(TelegramSubscription.chat_id == chat_id)
            .order_by(TelegramSubscription.created_at.desc())  # type: ignore[union-attr]
        )
        return [
            self._card(proposal, from_name, to_name)
            for proposal, from_name, to_name in result.all()
        ]

    async def find_tracked(self, chat_id: int, code: str) -> TrackedCard | None:
        """One tracked card of the chat resolved by track code.

        Args:
            chat_id: Telegram chat that owns the subscription.
            code: Card track code.

        Returns:
            Tracked card or None when the chat does not track it.
        """
        result = await self._session.exec(
            self._cards_select(
                TelegramSubscription.chat_id == chat_id,
                Proposal.track_code == code,
            )
        )
        cards = [
            self._card(proposal, from_name, to_name)
            for proposal, from_name, to_name in result.all()
        ]
        return cards[0] if cards else None

    async def untrack(self, chat_id: int, code: str) -> bool:
        """Drop the chat's subscription resolved by track code.

        Args:
            chat_id: Telegram chat unsubscribing.
            code: Card track code.

        Returns:
            True when a subscription row was deleted.
        """
        proposal_ids = select(Proposal.id).where(Proposal.track_code == code)
        result = await self._session.exec(
            delete(TelegramSubscription)
            .where(
                TelegramSubscription.chat_id == chat_id,
                TelegramSubscription.proposal_id.in_(proposal_ids),  # type: ignore[attr-defined]
            )
            .returning(TelegramSubscription.id)
            .execution_options(synchronize_session=False)
        )
        await commit_or_raise(self._session, "TelegramSubscription")
        return result.first() is not None

    @staticmethod
    def _cards_select(*conditions):
        """Joined subscription+proposal+niches select with WHERE parts."""
        from_niche = Niche.__table__.alias("from_niche")
        to_niche = Niche.__table__.alias("to_niche")
        return (
            select(Proposal, from_niche.c.name, to_niche.c.name)
            .join(TelegramSubscription,
                  TelegramSubscription.proposal_id == Proposal.id)
            .join(from_niche, Proposal.from_niche_id == from_niche.c.id)
            .join(to_niche, Proposal.to_niche_id == to_niche.c.id)
            .where(*conditions)
        )

    @staticmethod
    def _card(proposal: Proposal, from_name: str, to_name: str) -> TrackedCard:
        """Map a joined row to the bot-facing card DTO."""
        return TrackedCard(
            proposal_id=proposal.id,
            track_code=proposal.track_code,
            from_label=proposal.from_business_name or from_name,
            to_label=proposal.to_business_name or to_name,
            views=proposal.views,
            status=proposal.status,
        )
