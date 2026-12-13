"""Bundle of the repositories a proposal use case needs — one slot."""

from dataclasses import dataclass

from app.infrastructure.persistence.repositories.catalog import CatalogRepository
from app.infrastructure.persistence.repositories.proposal import (
    ProposalRepository,
)


@dataclass(frozen=True)
class ProposalRepos:
    """Session-bound persistence collaborators grouped for injection."""

    catalog: CatalogRepository
    proposal: ProposalRepository
