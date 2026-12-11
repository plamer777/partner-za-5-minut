"""Object storage contract: upload and fetch binary assets by key."""

from abc import ABC, abstractmethod


class ObjectStorage(ABC):
    """Key-value binary storage for uploaded assets (logos)."""

    @abstractmethod
    async def ensure_bucket(self) -> None:
        """Provision the backing bucket/container if missing."""

    @abstractmethod
    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """Store bytes under a key.

        Args:
            key: Object key inside the bucket.
            data: Binary payload.
            content_type: MIME type recorded on the object.
        """

    @abstractmethod
    async def get(self, key: str) -> tuple[bytes, str]:
        """Fetch an object.

        Args:
            key: Object key.

        Returns:
            (payload, content_type) of the stored object.

        Raises:
            KeyError-ish provider error when the key is missing.
        """

    @abstractmethod
    async def aclose(self) -> None:
        """Release connections and resources."""
