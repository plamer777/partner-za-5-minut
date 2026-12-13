"""Inline callback payloads: "trk:<action>:<code>"."""

from app.core.settings import TELEGRAM_CALLBACK_PREFIX


def parse_tracking_callback(data: str) -> tuple[str, str] | None:
    """Parse "trk:st:abc123" / "trk:del:abc123" / "trk:list".

    Args:
        data: Callback payload string.

    Returns:
        (action, code) — code empty for the list action — or None for
        foreign/stale payloads.
    """
    parts = (data or "").split(":")
    if len(parts) < 2 or parts[0] != TELEGRAM_CALLBACK_PREFIX:
        return None
    action = parts[1]
    if action == "list":
        return action, ""
    if action in {"st", "del"} and len(parts) == 3 and parts[2]:
        return action, parts[2]
    return None
