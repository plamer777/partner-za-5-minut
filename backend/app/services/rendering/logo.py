"""Logo normalization: decode, bound and re-encode uploads as PNG."""

import io

from PIL import Image, UnidentifiedImageError


class LogoDecodeError(ValueError):
    """Logo bytes could not be decoded as an image."""


class LogoNormalizer:
    """Turns arbitrary uploaded image bytes into a bounded PNG."""

    def normalize(self, data: bytes, max_side: int) -> bytes:
        """Decode, bound and re-encode the logo as PNG.

        Args:
            data: Uploaded image bytes.
            max_side: Longest allowed side in pixels.

        Returns:
            PNG bytes, longest side ≤ max_side.

        Raises:
            ValueError: Undecodable image.
        """
        try:
            image = Image.open(io.BytesIO(data))
            image.load()
        except (UnidentifiedImageError, OSError) as exc:
            raise LogoDecodeError from exc

        image.thumbnail((max_side, max_side))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
