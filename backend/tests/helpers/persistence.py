"""Persistence helpers: rows written on the real seeded catalog."""

import secrets

from app.infrastructure.persistence.models import Proposal
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ProposalRepository,
)
from sqlmodel.ext.asyncio.session import AsyncSession


async def make_proposal(
    session: AsyncSession, *, track_code: str | None = None
) -> Proposal:
    """Persist a proposal on seeded catalog ids.

    Args:
        session: Open session.
        track_code: Read-level tracking code; generated when omitted.

    Returns:
        New proposal record.
    """
    catalog = CatalogRepository(session)
    from_niche = await catalog.find_niche("salon")
    to_niche = await catalog.find_niche("coffee")
    mechanic = await catalog.find_mechanic("gift-check")
    return await ProposalRepository(session).save(
        Proposal(
            from_niche_id=from_niche.id,
            to_niche_id=to_niche.id,
            mechanic_id=mechanic.id,
            track_code=track_code or secrets.token_urlsafe(6),
        )
    )


async def make_proposal_id(session: AsyncSession) -> str:
    """Persist a proposal on seeded catalog ids.

    Args:
        session: Open session.

    Returns:
        New proposal id.
    """
    proposal = await make_proposal(session)
    return proposal.id
