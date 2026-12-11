"""Lifecycle status of a proposal's partner response."""

from enum import StrEnum


class ProposalStatus(StrEnum):
    """pending → accepted | declined; first answer wins."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
