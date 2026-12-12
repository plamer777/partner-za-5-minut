"""Storage-boundary errors: provider failures, no HTTP knowledge."""


class StorageError(Exception):
    """The object storage is unreachable or rejected the operation.

    Attributes:
        provider: Backend name (minio).
        cause: Original driver error or its description.
    """

    def __init__(self, provider: str, cause: Exception | str | None) -> None:
        """Build the error with the failing backend and cause.

        Args:
            provider: Backend name.
            cause: Original driver error or its description.
        """
        super().__init__(f"{provider} request failed: {cause}")
        self.provider = provider
        self.cause = cause


class StorageObjectMissing(Exception):
    """The requested object key does not exist in the bucket.

    Attributes:
        key: Missing object key.
    """

    def __init__(self, key: str) -> None:
        """Build the error naming the missing key.

        Args:
            key: Object key that was looked up.
        """
        super().__init__(f"no such object: {key}")
        self.key = key
