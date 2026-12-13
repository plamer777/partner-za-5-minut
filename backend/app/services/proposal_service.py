"""Use case: generate, personalize and serve partnership proposals."""

import base64
import hashlib
import hmac
import secrets

from fastapi import HTTPException, status

from app.core.settings import Settings
from app.domain.proposal_status import ProposalStatus
from app.infrastructure.persistence.models import Mechanic, Niche, Proposal
from app.infrastructure.persistence.repositories.proposal_repos import (
    ProposalRepos,
)
from app.infrastructure.storage.client import ObjectStorage
from app.infrastructure.storage.exceptions import (
    StorageError,
    StorageObjectMissing,
)
from app.schemas.proposals import (
    ContactChannel,
    ProposalCreate,
    ProposalDesign,
    ProposalOut,
)
from app.services.notifying.proposal_notifier import ProposalNotifier
from app.services.proposal_refs import ProposalRefs
from app.services.rendering.coupon import CouponSpec
from app.services.rendering.invitation import InvitationSpec
from app.services.rendering.pitch import PitchContext
from app.services.rendering.renderers import ProposalRenderers


class ProposalService:
    """Assembles a proposal: pair + mechanic + pitch + assets + responses."""

    def __init__(
        self,
        *,
        config: Settings,
        repos: ProposalRepos,
        renderers: ProposalRenderers,
        storage: ObjectStorage,
        notifier: ProposalNotifier,
    ) -> None:
        """Wire repositories, renderers and the asset storage.

        Args:
            config: App settings (logo limits).
            repos: Catalog/proposal repositories bundle.
            renderers: Pitch/PDF renderers bundle.
            storage: Object storage for logos.
            notifier: Subscriber notification collaborator.
        """
        self._config = config
        self._catalog_repo = repos.catalog
        self._proposal_repo = repos.proposal
        self._renderers = renderers
        self._storage = storage
        self._notifier = notifier

    async def create(self, body: ProposalCreate) -> ProposalOut:
        """Create a proposal and return its public card.

        Args:
            body: Wizard inputs (slugs, offer, addressee, branding).

        Returns:
            Proposal card with the share link.

        Raises:
            HTTPException: Unknown niche/mechanic slug or pair not in matrix.
        """
        from_niche, to_niche, mechanic, template = await self._resolve_inputs(body)

        pitch_text = (body.pitch_text or "").strip() or self._render_pitch(
            body, from_niche, to_niche, mechanic, template
        )
        # Capability token for the author's own card: issued once, stored as
        # a hash — respond() rejects calls that carry this key.
        manage_key = secrets.token_urlsafe(24)

        proposal = await self._proposal_repo.save(
            Proposal(
                from_niche_id=from_niche.id,
                to_niche_id=to_niche.id,
                mechanic_id=mechanic.id,
                to_business_name=body.to_business_name,
                to_business_address=body.to_business_address,
                author_name=body.author_name,
                from_business_name=body.from_business_name,
                from_business_address=body.from_business_address,
                contact_channels=[c.model_dump() for c in body.contacts],
                offer_text=body.offer_text,
                coupon_text=body.coupon_text,
                pitch_text=pitch_text,
                theme=body.theme,
                font=body.font,
                frame=body.frame,
                to_business_contacts=(
                    body.to_business_contacts.model_dump(exclude_none=True)
                    if body.to_business_contacts
                    else None
                ),
                manage_key_hash=self._manage_hash(manage_key),
                track_code=secrets.token_urlsafe(6),
            )
        )
        refs = ProposalRefs(from_niche, to_niche, mechanic)
        return self._to_out(
            proposal, refs, manage_key=manage_key, for_creator=True
        )

    async def preview_pitch(self, body: ProposalCreate) -> str:
        """Render the pitch letter without creating a proposal.

        Args:
            body: Wizard inputs (slugs + personalization fields).

        Returns:
            Rendered pitch text for the live preview.

        Raises:
            HTTPException: Unknown niche/mechanic slug or pair not in matrix.
        """
        from_niche, to_niche, mechanic, template = await self._resolve_inputs(body)
        return self._render_pitch(body, from_niche, to_niche, mechanic, template)

    async def get_and_register_view(
        self, proposal_id: str, creator_key: str | None = None
    ) -> ProposalOut:
        """Fetch a proposal card and count the view.

        Args:
            proposal_id: Public proposal identifier.
            creator_key: Author's manage key — the author's own opens
                must not inflate the view counter.

        Returns:
            Proposal card.

        Raises:
            HTTPException: No proposal with that id.
        """
        proposal, refs = await self._load(proposal_id)
        is_creator = self._is_creator(proposal, creator_key)
        if not is_creator:
            proposal = await self._proposal_repo.register_view(proposal)
            await self._notifier.notify_view(
                proposal, refs.from_niche, refs.to_niche
            )
        return self._to_out(proposal, refs, for_creator=is_creator)

    async def respond(
        self, proposal_id: str, action: str, creator_key: str | None = None
    ) -> ProposalOut:
        """Record the partner's first answer; repeats are rejected.

        Args:
            proposal_id: Public proposal identifier.
            action: "accept" or "decline".
            creator_key: Author's manage key — answering one's own card is
                rejected (first-write-wins would lock the real partner out).

        Returns:
            Updated proposal card.

        Raises:
            HTTPException: No proposal with that id.
            HTTPException: The caller is the proposal's creator.
            HTTPException: A response was already recorded.
        """
        proposal = await self._require(proposal_id)
        if self._is_creator(proposal, creator_key):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "forbidden: creator-respond")

        new_status = (
            ProposalStatus.ACCEPTED if action == "accept" else ProposalStatus.DECLINED
        )
        applied = await self._proposal_repo.respond_first_wins(proposal_id, new_status)
        if not applied:
            raise HTTPException(status.HTTP_409_CONFLICT, "conflict: proposal-answered")

        proposal, refs = await self._load(proposal_id)
        await self._notifier.notify_response(
            proposal, refs.from_niche, refs.to_niche, new_status
        )
        return self._to_out(proposal, refs)

    async def update_design(
        self, proposal_id: str, body: ProposalDesign
    ) -> ProposalOut:
        """Rewrite the card's palette/font/frame — creator only.

        Args:
            proposal_id: Public proposal identifier.
            body: New design ids plus the creator's manage key.

        Returns:
            Updated proposal card.

        Raises:
            HTTPException: No proposal with that id.
            HTTPException: The manage key does not match the card's hash.
        """
        proposal = await self._require(proposal_id)
        if not self._is_creator(proposal, body.creator_key):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, "forbidden: manage-key-mismatch"
            )

        proposal = await self._proposal_repo.update_design(
            proposal, theme=body.theme, font=body.font, frame=body.frame
        )
        refs = await self._load_refs(proposal)
        return self._to_out(proposal, refs, for_creator=True)

    async def attach_logo(
        self, proposal_id: str, data: bytes, content_type: str
    ) -> None:
        """Normalize an uploaded logo to PNG ≤512px and store it.

        Args:
            proposal_id: Public proposal identifier.
            data: Uploaded file bytes.
            content_type: Declared MIME type of the upload.

        Raises:
            HTTPException: No proposal with that id.
            HTTPException: Bad type, oversized or undecodable image.
        """
        proposal = await self._require(proposal_id)

        if content_type not in self._config.LOGO_ALLOWED_TYPES:
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "invalid: logo-type")
        if len(data) > self._config.LOGO_MAX_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "invalid: logo-size")

        try:
            png = self._renderers.logo.normalize(
                data, self._config.LOGO_MAX_SIDE
            )
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid: logo-decode") from exc

        key = f"logos/{proposal_id}.png"
        try:
            await self._storage.put(key, png, "image/png")
        except StorageError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"storage request failed: {exc}") from exc

        proposal.logo_key = key
        await self._proposal_repo.save(proposal)

    async def get_logo(self, proposal_id: str) -> tuple[bytes, str]:
        """Stream the stored logo of a proposal.

        Args:
            proposal_id: Public proposal identifier.

        Returns:
            (bytes, content_type) for the HTTP response.

        Raises:
            HTTPException: No proposal or no logo attached.
        """
        proposal = await self._require(proposal_id)
        if proposal.logo_key is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: logo {proposal_id}")
        try:
            return await self._storage.get(proposal.logo_key)
        except StorageObjectMissing as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: logo {proposal_id}") from exc
        except StorageError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"storage request failed: {exc}") from exc

    async def _logo_data_uri(self, proposal: Proposal) -> str | None:
        """Base64 data URI of the attached logo for PDF embedding.

        Args:
            proposal: Proposal record; logo_key may be unset.

        Returns:
            "data:image/png;base64,…" — None when no logo is attached or
            the stored object vanished.
        """
        if proposal.logo_key is None:
            return None
        try:
            data, _ = await self._storage.get(proposal.logo_key)
        except StorageObjectMissing:
            return None
        return "data:image/png;base64," + base64.b64encode(data).decode()

    async def qr_image(self, proposal_id: str, request_base: str) -> bytes:
        """Render the share link as a PNG QR code.

        Args:
            proposal_id: Public proposal identifier.
            request_base: Base URL the caller used to reach the API —
                PUBLIC_BASE_URL overrides it on deployments where the
                public origin differs (phone scans the QR code).

        Returns:
            PNG bytes.

        Raises:
            HTTPException: No proposal with that id.
        """
        proposal = await self._require(proposal_id)
        return self._renderers.coupon.render_qr(
            self._renderers.links.url(proposal.id, request_base)
        )

    async def coupon_pdf(self, proposal_id: str) -> bytes:
        """Render the printable client coupon for a proposal.

        Args:
            proposal_id: Public proposal identifier.

        Returns:
            PDF bytes.

        Raises:
            HTTPException: No proposal with that id.
        """
        proposal, refs = await self._load(proposal_id)
        from_label = proposal.from_business_name or refs.from_niche.name
        # The coupon speaks to the partner's client: dedicated client
        # wording first, then the pair slot's paired preset — never the
        # partner-facing offer with its mechanic jargon.
        presets = await self._catalog_repo.find_fit_presets(
            refs.from_niche.id, refs.to_niche.id, refs.mechanic.id
        ) or refs.mechanic.offer_presets
        offer = (
            (proposal.coupon_text or "").strip()
            or (presets[0]["coupon"] if presets else "")
            or refs.mechanic.default_offer
        )
        offer = offer[:1].upper() + offer[1:] if offer else offer

        # The coupon is the client-facing artifact: issuer identity, the
        # deal and where to redeem it — nothing else. No QR, no product
        # pitch: the partner prints and hands these out to clients.
        return self._renderers.coupon.render(
            CouponSpec(
                offer_text=offer,
                from_label=from_label,
                from_address=proposal.from_business_address,
                to_business_name=proposal.to_business_name,
                contacts=[
                    ContactChannel(**c)
                    for c in proposal.contact_channels or []
                ],
                theme=proposal.theme,
                font=proposal.font,
                frame=proposal.frame,
                logo_data_uri=await self._logo_data_uri(proposal),
            )
        )

    async def invitation_pdf(self, proposal_id: str, request_base: str) -> bytes:
        """Render the partner invitation letter PDF.

        Args:
            proposal_id: Public proposal identifier.
            request_base: Base URL the caller used to reach the API —
                PUBLIC_BASE_URL overrides it on deployments.

        Returns:
            PDF bytes.

        Raises:
            HTTPException: No proposal with that id.
        """
        proposal, refs = await self._load(proposal_id)
        to_label = proposal.to_business_name or refs.to_niche.name
        author_line = ", ".join(
            part for part in (proposal.author_name, proposal.from_business_name) if part
        ) or None

        # The QR carries the proposal link: scanning it opens the public
        # page where the partner answers in one tap.
        return self._renderers.invitation.render(
            InvitationSpec(
                pitch_text=proposal.pitch_text,
                to_label=to_label,
                author_line=author_line,
                share_url=self._renderers.links.url(proposal.id, request_base),
                theme=proposal.theme,
                font=proposal.font,
                logo_data_uri=await self._logo_data_uri(proposal),
            )
        )

    async def _require(self, proposal_id: str) -> Proposal:
        """Fetch a proposal or raise 404.

        Args:
            proposal_id: Public proposal identifier.

        Returns:
            Proposal record.

        Raises:
            HTTPException: No proposal with that id.
        """
        proposal = await self._proposal_repo.get_by_id(proposal_id)
        if proposal is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: proposal {proposal_id}")
        return proposal

    async def _load(
        self, proposal_id: str
    ) -> tuple[Proposal, ProposalRefs]:
        """Fetch a proposal with its referenced entities.

        Args:
            proposal_id: Public proposal identifier.

        Returns:
            (proposal, ProposalRefs).

        Raises:
            HTTPException: Missing proposal or broken references.
        """
        proposal = await self._require(proposal_id)
        refs = await self._load_refs(proposal)
        return proposal, refs

    async def _load_refs(self, proposal: Proposal) -> ProposalRefs:
        """Resolve the niche/mechanic entities a proposal references.

        Args:
            proposal: Fetched proposal record.

        Returns:
            ProposalRefs(from_niche, to_niche, mechanic).

        Raises:
            HTTPException: Broken references.
        """
        from_niche = await self._catalog_repo.get_niche(proposal.from_niche_id)
        to_niche = await self._catalog_repo.get_niche(proposal.to_niche_id)
        mechanic = await self._catalog_repo.get_mechanic(proposal.mechanic_id)
        if from_niche is None or to_niche is None or mechanic is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: proposal-references {proposal.id}")
        return ProposalRefs(from_niche, to_niche, mechanic)

    def _is_creator(self, proposal: Proposal, creator_key: str | None) -> bool:
        """Check a manage key against the card's stored hash.

        Args:
            proposal: Fetched proposal record.
            creator_key: Raw manage key sent by the caller.

        Returns:
            True when the key matches the card's manage-key hash.
        """
        return bool(
            creator_key
            and proposal.manage_key_hash
            and hmac.compare_digest(
                proposal.manage_key_hash, self._manage_hash(creator_key)
            )
        )

    async def _resolve_inputs(
        self, body: ProposalCreate
    ) -> tuple[Niche, Niche, Mechanic, str]:
        """Validate slugs and pick the pitch template for the pair+mechanic.

        Args:
            body: Wizard inputs.

        Returns:
            (from_niche, to_niche, mechanic, pitch_template).

        Raises:
            HTTPException: Any unknown slug or unrecommended mechanic.
        """
        from_niche = await self._catalog_repo.find_niche(body.from_slug)
        to_niche = await self._catalog_repo.find_niche(body.to_slug)
        mechanic = await self._catalog_repo.find_mechanic(body.mechanic_slug)
        if from_niche is None or to_niche is None or mechanic is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: niche-or-mechanic {body.from_slug}/{body.to_slug}/{body.mechanic_slug}")

        fit = await self._catalog_repo.find_partner_fit(from_niche.id, to_niche.id)
        if fit is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: fit {body.from_slug}→{body.to_slug}")

        fit_mechanic = await self._catalog_repo.find_fit_mechanic(fit.id, mechanic.id)
        template = fit_mechanic.pitch_template if fit_mechanic else ""
        return from_niche, to_niche, mechanic, template

    def _render_pitch(
        self,
        body: ProposalCreate,
        from_niche: Niche,
        to_niche: Niche,
        mechanic: Mechanic,
        template: str,
    ) -> str:
        """Render the pitch letter from the pair's template and wizard inputs.

        Args:
            body: Wizard inputs (personalization fields).
            from_niche: Author niche.
            to_niche: Partner niche.
            mechanic: Chosen mechanic.
            template: Pitch template resolved for the pair+mechanic.

        Returns:
            Rendered pitch text.
        """
        return self._renderers.pitch.render(
            template,
            PitchContext(
                from_niche=from_niche,
                to_niche=to_niche,
                mechanic=mechanic,
                to_business_name=body.to_business_name,
                author_name=body.author_name,
                from_business_name=body.from_business_name,
                contacts=body.contacts,
                offer_text=body.offer_text,
            ),
        )

    @staticmethod
    def _manage_hash(key: str) -> str:
        """Hash the manage key for storage — raw keys never reach the DB.

        Args:
            key: Issued manage key.

        Returns:
            SHA-256 hex digest.
        """
        return hashlib.sha256(key.encode()).hexdigest()

    def _to_out(
        self,
        proposal: Proposal,
        refs: ProposalRefs,
        *,
        manage_key: str | None = None,
        for_creator: bool = False,
    ) -> ProposalOut:
        """Map the record to its public card.

        Args:
            proposal: Proposal record.
            refs: Resolved niche/mechanic references.
            manage_key: Creator key — set only in the create() response.
            for_creator: Include the read-level track code and the bot
                deep link — creator-only, never served on the public card.

        Returns:
            ProposalOut for the API response.
        """
        return ProposalOut(
            id=proposal.id,
            share_path=f"/#/p/{proposal.id}",
            from_niche=refs.from_niche.name,
            to_niche=refs.to_niche.name,
            mechanic_name=refs.mechanic.name,
            to_business_name=proposal.to_business_name,
            to_business_address=proposal.to_business_address,
            author_name=proposal.author_name,
            from_business_name=proposal.from_business_name,
            from_business_address=proposal.from_business_address,
            contacts=[
                ContactChannel(**c) for c in proposal.contact_channels or []
            ],
            offer_text=proposal.offer_text,
            coupon_text=proposal.coupon_text,
            pitch_text=proposal.pitch_text,
            theme=proposal.theme,
            font=proposal.font,
            frame=proposal.frame,
            to_business_contacts=proposal.to_business_contacts,
            status=proposal.status,
            has_logo=proposal.logo_key is not None,
            manage_key=manage_key,
            track_code=proposal.track_code if for_creator else None,
            bot_url=(
                self._renderers.links.bot_link(proposal.track_code)
                if for_creator
                else None
            ),
            views=proposal.views,
            created_at=proposal.created_at,
        )
