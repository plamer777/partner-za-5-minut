from datetime import datetime
from uuid import uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.domain.proposal_status import ProposalStatus
from app.infrastructure.persistence.models.base import utcnow


class Proposal(SQLModel, table=True):
    """Generated partnership proposal reachable by a public link."""

    __tablename__ = "proposals"

    id: str = Field(default_factory=lambda: uuid4().hex[:12], primary_key=True)
    from_niche_id: int = Field(foreign_key="niches.id")
    to_niche_id: int = Field(foreign_key="niches.id")
    mechanic_id: int = Field(foreign_key="mechanics.id")
    to_business_name: str | None = None
    to_business_address: str | None = None
    author_name: str | None = None
    from_business_name: str | None = None
    from_business_address: str | None = None
    contact_channels: list[dict] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False)
    )
    offer_text: str = ""
    # Client-facing coupon wording; partner-facing offer_text stays for
    # the pitch — a coupon must not carry mechanic jargon.
    coupon_text: str | None = None
    pitch_text: str = ""
    theme: str = "choco"
    font: str = "sans"
    frame: str = "classic"
    to_business_contacts: dict | None = Field(
        default=None, sa_column=Column(JSONB, nullable=True)
    )
    logo_key: str | None = None
    manage_key_hash: str | None = None
    # Read-level secret: subscribes a chat and shows stats, grants no
    # edit rights — unlike manage_key it is safe to show the creator.
    track_code: str | None = Field(default=None, index=True)
    status: str = ProposalStatus.PENDING
    responded_at: datetime | None = None
    views: int = 0
    created_at: datetime = Field(default_factory=utcnow)
