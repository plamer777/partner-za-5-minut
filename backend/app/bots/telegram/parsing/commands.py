"""Command text parsing: /cmd args and bare track codes."""

from app.core.settings import TELEGRAM_DEEP_LINK_PREFIX, TRACK_CODE_RE


def split_command(text: str) -> tuple[str, list[str]]:
    """Split "/track abc123" into ("/track", ["abc123"]).

    Args:
        text: Raw message text.

    Returns:
        Command name and whitespace-split args.
    """
    parts = (text or "").split()
    if not parts:
        return "", []
    return parts[0].lstrip("/").split("@")[0], parts[1:]


def parse_track_code(args: list[str]) -> str | None:
    """Extract a plausible track code from command args.

    Args:
        args: Whitespace-split arguments after the command.

    Returns:
        Normalised code (deep-link prefix stripped) or None.
    """
    if not args:
        return None
    code = args[0].strip()
    if code.startswith(TELEGRAM_DEEP_LINK_PREFIX):
        code = code[len(TELEGRAM_DEEP_LINK_PREFIX):]
    return code if TRACK_CODE_RE.match(code) else None


def parse_start_payload(text: str) -> str | None:
    """Pull the deep-link payload out of "/start <payload>".

    Args:
        text: Raw /start message text.

    Returns:
        Track code when the payload is a subscribe link, else None.
    """
    _, args = split_command(text)
    if not args or not args[0].startswith(TELEGRAM_DEEP_LINK_PREFIX):
        return None
    return parse_track_code(args)
