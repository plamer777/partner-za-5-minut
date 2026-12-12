"""Repository over the proposals table."""

from sqlalchemy import update
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domain.proposal_status import ProposalStatus
from app.infrastructure.persistence.exceptions import commit_or_raise
from app.infrastructure.persistence.models import Proposal, utcnow


class ProposalRepository:
    """Persistence of partnership proposals."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Open async session of the request/operation.
        """
        self._session = session

    async def save(self, proposal: Proposal) -> Proposal:
        """Persist a new proposal.

        Args:
            proposal: Filled proposal record.

        Returns:
            The record after commit with assigned fields.
        """
        self._session.add(proposal)
        await commit_or_raise(self._session, "Proposal")
        await self._session.refresh(proposal)
        return proposal

    async def get_by_id(self, proposal_id: str) -> Proposal | None:
        """Fetch a proposal by public id.

        Args:
            proposal_id: Public proposal identifier.

        Returns:
            Proposal or None.
        """
        return await self._session.get(Proposal, proposal_id)

    async def register_view(self, proposal: Proposal) -> Proposal:
        """Increment the view counter of a proposal — atomically.

        A read-modify-write in Python loses concurrent increments;
        `views = views + 1` inside UPDATE serialises them in the row.

        Args:
            proposal: Fetched proposal record.

        Returns:
            The record refreshed with the current counter.
        """
        await self._session.exec(
            update(Proposal)
            .where(Proposal.id == proposal.id)
            .values(views=Proposal.views + 1)
        )
        await commit_or_raise(self._session, "Proposal")
        await self._session.refresh(proposal)
        return proposal

    async def update_design(
        self, proposal: Proposal, *, theme: str, font: str, frame: str
    ) -> Proposal:
        """Rewrite the card's visual design fields.

        Args:
            proposal: Fetched proposal record.
            theme: Palette preset id.
            font: Font family preset id.
            frame: Frame preset id.

        Returns:
            The record refreshed with the new design.
        """
        proposal.theme = theme
        proposal.font = font
        proposal.frame = frame
        await commit_or_raise(self._session, "Proposal")
        await self._session.refresh(proposal)
        return proposal

    async def respond_first_wins(
        self, proposal_id: str, status: ProposalStatus
    ) -> Proposal | None:
        """Write the partner response only while the proposal is pending.

        Args:
            proposal_id: Public proposal identifier.
            status: Response status to write.

        Returns:
            The updated record when this response arrived first,
            None when another response already landed.
        """
        result = await self._session.exec(
            update(Proposal)
            .where(
                Proposal.id == proposal_id,
                Proposal.status == ProposalStatus.PENDING,
            )
            .values(status=status, responded_at=utcnow())
            .returning(Proposal)  # type: ignore[arg-type]
        )
        await commit_or_raise(self._session, "Proposal")
        return result.first()
