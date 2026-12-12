"""Cache-boundary errors: provider failures, no HTTP knowledge."""


class CacheError(Exception):
    """The cache provider is unreachable or returned an error.

    Attributes:
        provider: Cache backend name (Redis).
        cause: Original driver error or its description.
    """

    def __init__(self, provider: str, cause: Exception | str | None) -> None:
        """Build the error with the failing backend and cause.

        Args:
            provider: Backend name.
            cause: Original transport/parsing error or its description.
        """
        super().__init__(f"{provider} request failed: {cause}")
        self.provider = provider
        self.cause = cause
