"""Geo-boundary errors: provider failures, no HTTP knowledge."""


class GeoProviderError(Exception):
    """A geo provider is unreachable, erroring or answered malformed.

    Attributes:
        provider: Provider name (Nominatim, Overpass, Geoapify, GeoChain).
        cause: Original transport/parsing error or its description.
    """

    def __init__(self, provider: str, cause: Exception | str | None) -> None:
        """Build the error with the failing provider and cause.

        Args:
            provider: Provider name.
            cause: Original transport/parsing error or its description.
        """
        super().__init__(f"{provider} request failed: {cause}")
        self.provider = provider
        self.cause = cause
