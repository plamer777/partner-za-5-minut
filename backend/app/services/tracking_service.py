"""Proposal tracking: chat subscriptions served to the Telegram bot.

The bot container is the only caller — the API-side event pushes live
in `ProposalNotifier`, a dependency-level collaborator of
`ProposalService`, so neither service depends on the other.
"""

from app.infrastructure.persistence.repositories.tracking import (
    TrackingRepository,
)
from app.schemas.tracking import TrackedCard


class TrackingService:
    """Subscribe chats to proposals and serve their status lookups."""

    def __init__(self, tracking_repo: TrackingRepository) -> None:
        """Wire the subscriptions repository.

        Args:
            tracking_repo: Session-bound subscription persistence.
        """
        self._tracking_repo = tracking_repo

    async def subscribe(
        self, chat_id: int, code: str
    ) -> tuple[TrackedCard | None, bool]:
        """Bind the chat to the proposal found by its track code.

        Args:
            chat_id: Telegram chat subscribing.
            code: Read-level track code printed on the creator's card.

        Returns:
            (card, created) — card is None when the code is unknown;
            created is False when the chat already tracked the card.
        """
        proposal = await self._tracking_repo.proposal_by_track_code(code.strip())
        if proposal is None:
            return None, False

        created = await self._tracking_repo.add_subscription(proposal.id, chat_id)
        card = await self._tracking_repo.find_tracked(chat_id, code.strip())
        return card, created

    async def list_tracked(self, chat_id: int) -> list[TrackedCard]:
        """All proposals the chat tracks.

        Args:
            chat_id: Telegram chat asking for its list.

        Returns:
            Tracked cards, newest subscription first.
        """
        return await self._tracking_repo.list_for_chat(chat_id)

    async def status(self, chat_id: int, code: str) -> TrackedCard | None:
        """One tracked card of the chat, resolved by track code.

        Args:
            chat_id: Telegram chat that owns the subscription.
            code: Card track code.

        Returns:
            Tracked card or None when the chat does not track it.
        """
        return await self._tracking_repo.find_tracked(chat_id, code.strip())

    async def unsubscribe(self, chat_id: int, code: str) -> bool:
        """Drop the chat's subscription resolved by track code.

        Args:
            chat_id: Telegram chat unsubscribing.
            code: Card track code.

        Returns:
            True when a subscription row was deleted.
        """
        return await self._tracking_repo.untrack(chat_id, code.strip())
