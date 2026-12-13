"""Printable coupon: Jinja HTML template rendered to PDF via WeasyPrint."""

from pathlib import Path

import weasyprint
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, ConfigDict, computed_field

from app.core.settings import Settings
from app.schemas.proposals import ContactChannel
from app.services.rendering.qr import QrRenderer


class CouponSpec(BaseModel):
    """Everything one coupon render needs.

    Attributes:
        offer_text: The deal (discount, gift, ...).
        from_label: Issuer identity — business name or niche.
        from_address: Where the client redeems the coupon.
        to_business_name: Partner handing the coupon out, if concrete.
        contacts: Author's contact channels for the footer.
        theme: Card theme id (choco/graphite/ivory/forest).
        font: Typeface preset (sans/serif).
        frame: Border preset (classic/ticket/minimal).
        logo_data_uri: Issuer logo as a data URI, if attached.
    """

    model_config = ConfigDict(frozen=True)

    offer_text: str
    from_label: str
    from_address: str | None
    to_business_name: str | None
    contacts: list[ContactChannel] = []
    theme: str = "choco"
    logo_data_uri: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def contact_lines(self) -> list[str]:
        """Channels as display lines — model_dump flattens channels to
        dicts, so the template joins these pre-rendered strings.

        Returns:
            Display strings like "+7…", "Telegram: @nick".
        """
        return [c.display for c in self.contacts]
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
        html = self._env.get_template("coupon.html").render(
            **spec.model_dump(),
            font_dir=self._font_dir.as_uri(),
        )
        return weasyprint.HTML(string=html).write_pdf()
