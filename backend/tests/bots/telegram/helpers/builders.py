"""Builders for bot-layer fixtures."""

from app.schemas.tracking import TrackedCard


def tracked_card(**overrides) -> TrackedCard:
    """A tracked card with sane defaults.

    Args:
        **overrides: Field values to replace.

    Returns:
        Frozen TrackedCard.
    """
    fields = {
        "proposal_id": "abc123def456",
        "track_code": "tc01",
        "from_label": "Салон «Ласка»",
        "to_label": "Кофейня «Beans»",
        "views": 3,
        "status": "pending",
    }
    fields.update(overrides)
    return TrackedCard(**fields)
