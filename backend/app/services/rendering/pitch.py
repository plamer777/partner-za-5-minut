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
    from_business_name: str | None
    contact_text: str | None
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
        # The business name replaces the niche label: the user enters the
        # full form («салон «Ателье»»), quoting twice would duplicate it.
        from_label = (
            context.from_business_name.strip()
            if context.from_business_name
            else context.from_niche.name.lower()
        )

        contact_line = f"Написать мне: {context.contact_text}" if context.contact_text else ""
        text = (template or DEFAULT_PITCH_TEMPLATE).format(
            from_niche=from_label,
            to_niche=context.to_niche.name.lower(),
            to_business=addressee,
            author=context.author_name or "владелец бизнеса",
            offer=offer,
            contact=contact_line,
            from_business=context.from_business_name or "",
        ).strip()

        # Templates without a {contact} slot still get the line appended.
        if contact_line and "{contact}" not in (template or DEFAULT_PITCH_TEMPLATE):
            text += f"\n\n{contact_line}"
        return text
