"""MinIO implementation of ObjectStorage.

The `minio` SDK is synchronous; calls run in a thread via asyncio.to_thread
so the event loop is never blocked.
"""

import asyncio
import io
import logging
from urllib.parse import urlparse

from minio import Minio
from minio.error import S3Error

from app.core.settings import Settings
from app.infrastructure.storage.client import ObjectStorage
from app.infrastructure.storage.exceptions import (
    StorageError,
    StorageObjectMissing,
)

logger = logging.getLogger(__name__)


class MinioStorage(ObjectStorage):
    """S3-compatible object storage backed by MinIO."""

    def __init__(self, config: Settings) -> None:
        """Build the MinIO client from settings.

        Args:
            config: App settings with S3_* fields.
        """
        parsed = urlparse(config.S3_ENDPOINT)
        self._bucket = config.S3_BUCKET
        self._client = Minio(
            parsed.netloc or parsed.path,
            access_key=config.S3_ACCESS_KEY,
            secret_key=config.S3_SECRET_KEY,
            secure=parsed.scheme == "https",
            region=config.S3_REGION,
        )

    async def ensure_bucket(self) -> None:
        """Create the bucket when missing; storage absence is not fatal.

        Logs and swallows provider errors — the app must boot without
        MinIO; only logo endpoints degrade.
        """
        try:
            exists = await asyncio.to_thread(self._client.bucket_exists, self._bucket)
            if not exists:
                await asyncio.to_thread(self._client.make_bucket, self._bucket)
        except (OSError, S3Error) as exc:
            logger.warning("bucket check failed: %s", exc)

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """Store bytes under a key.

        Args:
            key: Object key inside the bucket.
            data: Binary payload.
            content_type: MIME type recorded on the object.

        Raises:
            StorageError: When the provider rejects the write.
        """
        try:
            await asyncio.to_thread(
                self._client.put_object,
                self._bucket,
                key,
                io.BytesIO(data),
                len(data),
                content_type=content_type,
            )
        except (OSError, S3Error) as exc:
            raise StorageError("minio", exc) from exc

    async def get(self, key: str) -> tuple[bytes, str]:
        """Fetch an object.

        Args:
            key: Object key.

        Returns:
            (payload, content_type) of the stored object.

        Raises:
            StorageObjectMissing: The key does not exist.
            StorageError: Provider failure.
        """
        response = None
        try:
            response = await asyncio.to_thread(
                self._client.get_object, self._bucket, key
            )
            data = await asyncio.to_thread(response.read)
            content_type = response.headers.get("content-type", "application/octet-stream")
        except S3Error as exc:
            if exc.code == "NoSuchKey":
                raise StorageObjectMissing(key) from exc
            raise StorageError("minio", exc) from exc
        except OSError as exc:
            raise StorageError("minio", exc) from exc
        finally:
            if response is not None:
                response.close()
                response.release_conn()

        return data, content_type

    async def aclose(self) -> None:
        """No persistent connections to release for the minio client."""
