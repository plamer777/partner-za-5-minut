"""Domain errors as HTTPException subclasses: each carries its status code.

The API layer does not translate exceptions manually — the stock FastAPI
handler emits `status_code` and `detail` by itself.
"""

from fastapi import HTTPException


class NotFoundError(HTTPException):
    """A requested entity does not exist (niche, niche pair, proposal).

    Attributes:
        entity: Kind of the missing entity.
        ident: Identifier that was looked up.
    """

    def __init__(self, entity: str, ident: str = "") -> None:
        """Build the 404 from the entity kind and its identifier.

        Args:
            entity: Entity kind — niche, fit, proposal, address.
            ident: Identifier — slug, pair, proposal id.
        """
        what = f"{entity} {ident}".rstrip()
        super().__init__(status_code=404, detail=f"not found: {what}")
        self.entity = entity
        self.ident = ident


class ExternalServiceError(HTTPException):
    """An external provider is unreachable or returned an error → 502.

    Attributes:
        provider: Name of the provider whose call failed.
    """

    def __init__(self, provider: str, cause: Exception | str | None) -> None:
        """Build the 502 with the failing provider and cause.

        Args:
            provider: Provider name (Nominatim, Overpass).
            cause: Original transport/parsing error or its description.
        """
        super().__init__(
            status_code=502, detail=f"{provider} request failed: {cause}"
        )
        self.provider = provider
