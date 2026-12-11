"""Pitch text assembly: mechanic template + wizard inputs."""

from pydantic import BaseModel, ConfigDict

from app.core.settings import DEFAULT_PITCH_TEMPLATE
from app.infrastructure.persistence.models import Mechanic, Niche


class PitchContext(BaseModel):
    """Everything substituted into the pitch template.

    Attributes:
        from_niche: Author's niche.
        to_niche: Partner niche.
        mechanic: Chosen mechanic (provides the default offer).
        to_business_name: Name of the real addressee business, if chosen.
        author_name: How the author signs.
        offer_text: Offer conditions from the user.
    """

    model_config = ConfigDict(frozen=True)

    from_niche: Niche
    to_niche: Niche
    mechanic: Mechanic
    to_business_name: str | None
    author_name: str | None
    offer_text: str


class PitchRenderer:
    """Renders the pitch text by substituting context into a template."""

    def render(self, template: str, context: PitchContext) -> str:
        """Render the pitch text for a proposal.

        Args:
            template: Mechanic template with placeholders; empty → default.
            context: Substitution values.

        Returns:
            Ready proposal text to send to the partner.
        """
        offer = context.offer_text.strip() or context.mechanic.default_offer
        addressee = context.to_business_name or context.to_niche.name

        return (template or DEFAULT_PITCH_TEMPLATE).format(
            from_niche=context.from_niche.name.lower(),
            to_niche=context.to_niche.name.lower(),
            to_business=addressee,
            author=context.author_name or "владелец бизнеса",
            offer=offer,
        ).strip()
