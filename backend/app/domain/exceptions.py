"""Domain errors: plain exceptions carrying their HTTP mapping.

Each error knows the status code it deserves, but holds no FastAPI
types — the single handler in main.py renders `status_code` + `detail`
as the response. Services raise these; infrastructure layers raise
their own typed errors which services translate.
"""


class DomainError(Exception):
    """Base for expected domain failures with an HTTP mapping.

    Attributes:
        status_code: HTTP status the API layer responds with.
        detail: Safe detail string for the response body.
    """

    status_code: int = 500

    def __init__(self, detail: str) -> None:
        """Build the error with its response detail.

        Args:
            detail: Short safe description for the response body.
        """
        super().__init__(detail)
        self.detail = detail


class NotFoundError(DomainError):
    """A requested entity does not exist (niche, niche pair, proposal).

    Attributes:
        entity: Kind of the missing entity.
        ident: Identifier that was looked up.
    """

    status_code = 404

    def __init__(self, entity: str, ident: str = "") -> None:
        """Build the 404 from the entity kind and its identifier.

        Args:
            entity: Entity kind — niche, fit, proposal, address.
            ident: Identifier — slug, pair, proposal id.
        """
        what = f"{entity} {ident}".rstrip()
        super().__init__(f"not found: {what}")
        self.entity = entity
        self.ident = ident


class ConflictError(DomainError):
    """The operation conflicts with existing state (already responded)."""

    status_code = 409

    def __init__(self, what: str) -> None:
        """Build the 409 describing the conflicting state.

        Args:
            what: Short token describing the conflict.
        """
        super().__init__(f"conflict: {what}")


class ForbiddenError(DomainError):
    """The actor is known but not allowed to perform the action → 403."""

    status_code = 403

    def __init__(self, what: str) -> None:
        """Build the 403 naming the denied action.

        Args:
            what: Short token naming the forbidden operation.
        """
        super().__init__(f"forbidden: {what}")


class ValidationError(DomainError):
    """Request payload fails domain validation → 422.

    Attributes:
        what: Short token naming the invalid field.
    """

    status_code = 422

    def __init__(self, what: str) -> None:
        """Build the 422 naming the invalid field.

        Args:
            what: Short token naming the invalid value.
        """
        super().__init__(f"invalid: {what}")
        self.what = what


class ExternalServiceError(DomainError):
    """An external provider is unreachable or returned an error → 502.

    Services raise this after translating the infrastructure error
    (GeoProviderError, StorageError, CacheError) at the boundary.

    Attributes:
        provider: Name of the provider whose call failed.
    """

    status_code = 502

    def __init__(self, provider: str, cause: Exception | str | None) -> None:
        """Build the 502 with the failing provider and cause.

        Args:
            provider: Provider name (Nominatim, Overpass).
            cause: Original transport/parsing error or its description.
        """
        super().__init__(f"{provider} request failed: {cause}")
        self.provider = provider
