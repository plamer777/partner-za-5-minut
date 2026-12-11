"""Printable coupon: Jinja HTML template rendered to PDF via WeasyPrint."""

import base64
from pathlib import Path

import weasyprint
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.settings import Settings
from app.services.rendering.qr import QrRenderer


class CouponRenderer:
    """Renders the proposal coupon: HTML template -> PDF bytes."""

    def __init__(self, config: Settings, qr_renderer: QrRenderer) -> None:
        """Bind the template environment and the QR renderer.

        Args:
            config: App settings with PDF_FONT_DIR and COUPON_TEMPLATE_DIR.
            qr_renderer: QR code renderer for the embedded link image.
        """
        self._font_dir = Path(config.PDF_FONT_DIR)
        self._qr_renderer = qr_renderer
        self._env = Environment(
            loader=FileSystemLoader(config.COUPON_TEMPLATE_DIR),
            autoescape=select_autoescape(["html"]),
        )

    def render_qr(self, url: str) -> bytes:
        """Render a share link as a PNG QR code.

        Args:
            url: Absolute link encoded in the code.

        Returns:
            PNG bytes.
        """
        return self._qr_renderer.render(url)

    def render(
        self,
        *,
        offer_text: str,
        from_label: str,
        to_label: str,
        contact_text: str | None,
        share_url: str,
        theme: str = "choco",
    ) -> bytes:
        """Compose the coupon PDF.

        Args:
            offer_text: The deal (discount, gift, ...).
            from_label: Who gives it (business name or niche).
            to_label: Partner business addressed on the proposal.
            contact_text: Optional contact line.
            share_url: Public proposal link encoded into the QR.
            theme: Card theme id (choco/graphite/ivory/forest).

        Returns:
            PDF bytes.
        """
        qr_data_uri = (
            "data:image/png;base64,"
            + base64.b64encode(self._qr_renderer.render(share_url)).decode()
        )
        html = self._env.get_template("coupon.html").render(
            offer_text=offer_text,
            from_label=from_label,
            to_label=to_label,
            contact_text=contact_text,
            share_url=share_url,
            theme=theme,
            qr_data_uri=qr_data_uri,
            font_dir=self._font_dir.as_uri(),
        )
        return weasyprint.HTML(string=html).write_pdf()
