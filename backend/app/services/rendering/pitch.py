"""Pitch text assembly: mechanic template + wizard inputs."""

from pydantic import BaseModel, ConfigDict

from app.core.settings import DEFAULT_PITCH_TEMPLATE
from app.infrastructure.persistence.models import Mechanic, Niche
from app.schemas.proposals import ContactChannel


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
    contacts: list[ContactChannel]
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
        niche_name = context.from_niche.name.lower()
        raw_name = (context.from_business_name or "").strip()
        # A bare brand name reads ambiguously in the sentence — anchor it
        # with the niche: "салон красоты «Ласка»". Full forms entered by
        # the user («салон «Ласка»») pass through so quoting never doubles.
        if not raw_name or raw_name.lower() == niche_name:
            from_label = niche_name
        elif "«" in raw_name or '"' in raw_name or niche_name in raw_name.lower():
            from_label = raw_name
        else:
            from_label = f"{niche_name} «{raw_name}»"

        contact_line = (
            "Контакты для связи:\n"
            + "\n".join(c.labeled_display for c in context.contacts)
            if context.contacts else ""
        )
        text = (template or DEFAULT_PITCH_TEMPLATE).format(
            from_niche=from_label,
            to_niche=context.to_niche.name.lower(),
            to_business=addressee,
            author=context.author_name or "владелец бизнеса",
            offer=offer,
            contact=contact_line,
            # The name already sits inside from_label — templates that append
            # {from_business} after {from_niche} must not repeat it.
            from_business="",
        ).strip()

        # Templates without a {contact} slot still get the line appended.
        if contact_line and "{contact}" not in (template or DEFAULT_PITCH_TEMPLATE):
            text += f"\n\n{contact_line}"
        return text
