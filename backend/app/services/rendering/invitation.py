"""Partner invitation letter: Jinja HTML template rendered to PDF via WeasyPrint."""

import base64
from pathlib import Path

import weasyprint
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, ConfigDict

from app.core.settings import Settings
from app.services.rendering.qr import QrRenderer


class InvitationSpec(BaseModel):
    """Everything one invitation letter render needs.

    Attributes:
        pitch_text: The proposal letter shown on the public page.
        pair_label: Niche pair title («Салон красоты ↔ Кофейня»).
        to_label: Concrete addressee business or niche name.
        author_line: Signature (author + business), if provided.
        contact_text: Optional contact line.
        share_url: Proposal page link encoded into the QR.
        theme: Card theme id (choco/graphite/ivory/forest).
        font: Typeface preset (sans/serif).
    """

    model_config = ConfigDict(frozen=True)

    pitch_text: str
    pair_label: str
    to_label: str
    author_line: str | None
    contact_text: str | None
    share_url: str
    theme: str = "choco"
    font: str = "sans"


class InvitationRenderer:
    """Renders the partner invitation letter: HTML template -> PDF bytes."""

    def __init__(self, config: Settings, qr_renderer: QrRenderer) -> None:
        """Bind the template environment and the QR renderer.

        Args:
            config: App settings with PDF_FONT_DIR and COUPON_TEMPLATE_DIR.
            qr_renderer: QR code renderer for the proposal link image.
        """
        self._font_dir = Path(config.PDF_FONT_DIR)
        self._qr_renderer = qr_renderer
        self._env = Environment(
            loader=FileSystemLoader(config.COUPON_TEMPLATE_DIR),
            autoescape=select_autoescape(["html"]),
        )

    def render(self, spec: InvitationSpec) -> bytes:
        """Compose the invitation letter PDF.

        Args:
            spec: Letter content and style presets.

        Returns:
            PDF bytes.
        """
        qr_data_uri = (
            "data:image/png;base64,"
            + base64.b64encode(self._qr_renderer.render(spec.share_url)).decode()
        )
        html = self._env.get_template("invitation.html").render(
            **spec.model_dump(),
            qr_data_uri=qr_data_uri,
            font_dir=self._font_dir.as_uri(),
        )
        return weasyprint.HTML(string=html).write_pdf()
