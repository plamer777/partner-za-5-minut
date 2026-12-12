"""Printable coupon: Jinja HTML template rendered to PDF via WeasyPrint."""

import base64
from pathlib import Path

import weasyprint
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, ConfigDict

from app.core.settings import Settings
from app.services.rendering.qr import QrRenderer


class CouponSpec(BaseModel):
    """Everything one coupon render needs.

    Attributes:
        offer_text: The deal (discount, gift, ...).
        from_label: Issuer identity — business name or niche.
        from_address: Where the client redeems the coupon.
        to_business_name: Partner handing the coupon out, if concrete.
        contact_text: Optional contact line.
        site_url: Public product link encoded into the QR (viral hook).
        theme: Card theme id (choco/graphite/ivory/forest).
        font: Typeface preset (sans/serif).
        frame: Border preset (classic/ticket/minimal).
    """

    model_config = ConfigDict(frozen=True)

    offer_text: str
    from_label: str
    from_address: str | None
    to_business_name: str | None
    contact_text: str | None
    site_url: str
    theme: str = "choco"
    font: str = "sans"
    frame: str = "classic"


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

    def render(self, spec: CouponSpec) -> bytes:
        """Compose the coupon PDF.

        Args:
            spec: Coupon content and style presets.

        Returns:
            PDF bytes.
        """
        qr_data_uri = (
            "data:image/png;base64,"
            + base64.b64encode(self._qr_renderer.render(spec.site_url)).decode()
        )
        html = self._env.get_template("coupon.html").render(
            **spec.model_dump(),
            qr_data_uri=qr_data_uri,
            font_dir=self._font_dir.as_uri(),
        )
        return weasyprint.HTML(string=html).write_pdf()
