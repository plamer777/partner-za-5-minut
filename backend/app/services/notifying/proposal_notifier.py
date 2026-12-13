"""Pushes proposal events to subscribed Telegram chats.

A dependency-level collaborator: ProposalService calls notify_* when an
event happens; the notification itself — subscriber lookup, text, guarded
send — lives here, not inside a peer service.
"""

import logging

from app.domain.proposal_status import ProposalStatus
from app.infrastructure.persistence.models import Niche, Proposal
from app.infrastructure.persistence.repositories.tracking import (
    TrackingRepository,
)
from app.infrastructure.telegram.sender import TelegramSender

logger = logging.getLogger(__name__)


class ProposalNotifier:
    """Broadcasts view/response events to a proposal's subscribers."""

    def __init__(
        self, tracking_repo: TrackingRepository, sender: TelegramSender
    ) -> None:
        """Wire the subscriptions repository and the Bot API sender.

        Args:
            tracking_repo: Session-bound subscription persistence.
            sender: Outbound Bot API client.
        """
        self._tracking_repo = tracking_repo
        self._sender = sender

    async def notify_view(
        self, proposal: Proposal, from_niche: Niche, to_niche: Niche
    ) -> None:
        """Tell subscribed chats about a counted view.

        Args:
            proposal: Card that was opened.
            from_niche: Author niche (title fallback).
            to_niche: Partner niche (title fallback).
        """
        text = (
            f"👁 Новый просмотр карточки «{self._title(proposal, from_niche, to_niche)}»\n"
            f"Всего просмотров: {proposal.views}"
        )
        await self._broadcast(proposal.id, text)

    async def notify_response(
        self,
        proposal: Proposal,
        from_niche: Niche,
        to_niche: Niche,
        status: ProposalStatus,
    ) -> None:
        """Tell subscribed chats about the partner's answer.

        Args:
            proposal: Answered card.
            from_niche: Author niche (title fallback).
            to_niche: Partner niche (title fallback).
            status: Accepted or declined.
        """
        verdict = (
            "принял предложение ✅"
            if status == ProposalStatus.ACCEPTED
            else "отклонил ❌"
        )
        text = (
            f"💬 Партнёр ответил по карточке "
            f"«{self._title(proposal, from_niche, to_niche)}»: {verdict}"
        )
        await self._broadcast(proposal.id, text)

    async def _broadcast(self, proposal_id: str, text: str) -> None:
        """Send one text to every subscribed chat; never raise."""
        try:
            chat_ids = await self._tracking_repo.chat_ids_for(proposal_id)
        except Exception:
            logger.exception("tracking: subscriber lookup failed")
            return

        for chat_id in chat_ids:
            try:
                await self._sender.send(chat_id, text)
            except Exception:
                logger.exception("tracking: notify chat %s failed", chat_id)

    @staticmethod
    def _title(proposal: Proposal, from_niche: Niche, to_niche: Niche) -> str:
        """Human pair label for notification texts."""
        return (
            f"{proposal.from_business_name or from_niche.name}"
            f" → {proposal.to_business_name or to_niche.name}"
        )
