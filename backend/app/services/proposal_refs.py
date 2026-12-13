"""Resolved catalog references a proposal card needs for rendering."""

from typing import NamedTuple

from app.infrastructure.persistence.models import Mechanic, Niche


class ProposalRefs(NamedTuple):
    """The three catalog entities every proposal references.

    Bundle for the (from_niche, to_niche, mechanic) triple that used to
    travel as positional parameters — same precedent as ProposalRepos.
    """

    from_niche: Niche
    to_niche: Niche
    mechanic: Mechanic
