"""User-facing error texts."""


class ErrorRenderer:
    """Render known failures and the generic fallback."""

    def render(self, detail: str) -> str:
        """Wrap a known, user-fixable problem."""
        return f"⚠️ {detail}"

    def render_unavailable(self) -> str:
        """Generic failure for unexpected errors."""
        return "⚠️ Сервис временно недоступен. Попробуйте позже."
