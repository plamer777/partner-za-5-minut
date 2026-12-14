from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.settings import CONTACT_LABELS

ProposalTheme = Literal["choco", "graphite", "ivory", "forest"]
ProposalFont = Literal[
    "sans", "serif", "montserrat", "ptsans", "ptserif", "playfair",
    "caveat", "marck", "badscript",
]
ProposalFrame = Literal["classic", "ticket", "minimal"]

ContactType = Literal[
    "phone", "telegram", "whatsapp", "email", "vk", "max", "other"
]


class ContactChannel(BaseModel):
    """One way to reach the proposal's author.

    Attributes:
        type: Channel kind — renders with a label unless it is a plain
            phone number or free-form contact.
        value: The contact itself (number, handle, address).
    """

    model_config = ConfigDict(frozen=True)

    type: ContactType = "other"
    value: str = Field(max_length=120)

    @property
    def display(self) -> str:
        """Human-readable form: 'Telegram: @nick' or a bare phone number.

        Returns:
            Labeled value for named channels, raw value otherwise.
        """
        label = CONTACT_LABELS.get(self.type)
        return f"{label}: {self.value}" if label else self.value

    @property
    def labeled_display(self) -> str:
        """Always-labeled form for the multi-line pitch contact block.

        Returns:
            'Телефон: +7…' / 'Telegram: @nick' — a label even for types
            that render bare inside the one-line coupon footer.
        """
        if self.type == "phone":
            return f"Телефон: {self.value}"
        label = CONTACT_LABELS.get(self.type)
        return f"{label}: {self.value}" if label else self.value


class PartnerContacts(BaseModel):
    """Public contact channels found on the partner business."""

    model_config = ConfigDict(frozen=True)

    phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=300)
    email: str | None = Field(default=None, max_length=120)
    telegram: str | None = Field(default=None, max_length=80)
    instagram: str | None = Field(default=None, max_length=80)


class ProposalCreate(BaseModel):
    """Wizard inputs for proposal generation."""

    from_slug: str
    to_slug: str
    mechanic_slug: str
    to_business_name: str | None = Field(default=None, max_length=200)
    to_business_address: str | None = Field(default=None, max_length=300)
    author_name: str | None = Field(default=None, max_length=80)
    from_business_name: str | None = Field(default=None, max_length=120)
    from_business_address: str | None = Field(default=None, max_length=300)
    contacts: list[ContactChannel] = Field(default_factory=list, max_length=5)
    offer_text: str = Field(default="", max_length=200)
    coupon_text: str | None = Field(default=None, max_length=120)
    pitch_text: str | None = Field(default=None, max_length=1000)
    theme: ProposalTheme = "choco"
    font: ProposalFont = "sans"
    frame: ProposalFrame = "classic"
    to_business_contacts: PartnerContacts | None = None

    @field_validator("offer_text")
    @classmethod
    def _offer_lowercase(cls, value: str) -> str:
        """Partner-facing offer reads as a sentence continuation.

        Args:
            value: Raw typed offer.

        Returns:
            Same text with a lowercase first letter — interior capitals
            (brand names) are kept.
        """
        return value[:1].lower() + value[1:] if value else value

    @field_validator("coupon_text")
    @classmethod
    def _coupon_capitalized(cls, value: str | None) -> str | None:
        """Client-facing coupon reads as a standalone phrase.

        Args:
            value: Raw typed coupon text.

        Returns:
            Same text with a capitalized first letter.
        """
        return value[:1].upper() + value[1:] if value else value


class ProposalRespond(BaseModel):
    """Partner's answer on the public page.

    Attributes:
        action: accept or decline.
        creator_key: Creator's manage key — sending it proves the actor is
            the proposal's author, who must not answer his own card.
    """

    action: Literal["accept", "decline"]
    creator_key: str | None = Field(default=None, max_length=80)


class ProposalDesign(BaseModel):
    """Creator's design update for an existing proposal card.

    Attributes:
        creator_key: Manage key proving the caller owns the card.
    """

    creator_key: str = Field(max_length=80)
    theme: ProposalTheme
    font: ProposalFont
    frame: ProposalFrame


class PitchPreview(BaseModel):
    """Rendered pitch letter for the wizard's live preview."""

    pitch_text: str


class ProposalOut(BaseModel):
    """Public proposal card served at the share link."""

    model_config = ConfigDict(frozen=True)

    id: str
    share_path: str
    from_niche: str
    to_niche: str
    mechanic_name: str
    to_business_name: str | None
    to_business_address: str | None
    author_name: str | None
    from_business_name: str | None
    from_business_address: str | None
    contacts: list[ContactChannel]
    offer_text: str
    coupon_text: str | None
    pitch_text: str
    theme: str
    font: str
    frame: str
    to_business_contacts: dict | None
    status: str
    has_logo: bool
    manage_key: str | None = None
    # Read-level subscription code + bot deep link — only ever filled
    # for the creator, never on the public card.
    track_code: str | None = None
    bot_url: str | None = None
    views: int
    created_at: datetime
