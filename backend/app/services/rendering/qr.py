"""QR code rendering for proposal share links."""

import io

import qrcode


class QrRenderer:
    """Renders a URL as a PNG QR code."""

    def render(self, url: str) -> bytes:
        """Render the share link as PNG bytes.

        Args:
            url: Absolute link encoded in the code.

        Returns:
            PNG bytes.
        """
        image = qrcode.make(url)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
