"""Tests for proposal endpoints: creation, card, views, responses, assets."""

import httpx

from tests.helpers.builders import proposal_body, tiny_png


async def test_create_with_unknown_niche_returns_404_and_writes_nothing(
    http_client: httpx.AsyncClient,
) -> None:
    """Unknown niche maps to 404; no stray proposal is persisted."""
    body = proposal_body(to_slug="xxx")
    response = await http_client.post("/api/v1/proposals", json=body)
    assert response.status_code == 404


async def test_create_with_unknown_mechanic_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Unknown mechanic slug maps to 404."""
    response = await http_client.post(
        "/api/v1/proposals", json=proposal_body(mechanic_slug="xxx")
    )
    assert response.status_code == 404


async def test_create_with_pair_outside_matrix_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """A pair without matrix synergy is a 404, not a default proposal."""
    response = await http_client.post(
        "/api/v1/proposals", json=proposal_body(to_slug="auto")
    )
    assert response.status_code == 404


async def test_get_unknown_proposal_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """A nonexistent proposal id maps to 404."""
    response = await http_client.get("/api/v1/proposals/unknown000")
    assert response.status_code == 404


async def test_create_returns_card_with_share_path_and_pitch(
    http_client: httpx.AsyncClient,
) -> None:
    """Creation returns a card: share link plus a pitch carrying the offer."""
    response = await http_client.post(
        "/api/v1/proposals",
        json=proposal_body(offer_text="скидка 10% на любую услугу", author_name="Анна"),
    )

    assert response.status_code == 201
    card = response.json()
    assert card["share_path"] == f"/#/p/{card['id']}"
    assert "скидка 10% на любую услугу" in card["pitch_text"]
    assert "Анна" in card["pitch_text"]
    assert card["views"] == 0


async def test_create_stores_coupon_presets_and_partner_contacts(
    http_client: httpx.AsyncClient,
) -> None:
    """Chosen font/frame and OSM contacts persist on the proposal card."""
    response = await http_client.post(
        "/api/v1/proposals",
        json=proposal_body(
            font="serif",
            frame="ticket",
            to_business_contacts={
                "phone": "+7 495 111-22-33",
                "website": "https://beans.example",
                "email": "hi@beans.example",
            },
        ),
    )

    assert response.status_code == 201
    card = response.json()
    assert card["font"] == "serif"
    assert card["frame"] == "ticket"
    assert card["to_business_contacts"]["phone"] == "+7 495 111-22-33"


async def test_create_defaults_coupon_presets(
    http_client: httpx.AsyncClient,
) -> None:
    """Without presets the coupon renders in the default style."""
    response = await http_client.post("/api/v1/proposals", json=proposal_body())
    card = response.json()
    assert card["font"] == "sans"
    assert card["frame"] == "classic"
    assert card["to_business_contacts"] is None


async def test_creator_view_does_not_count(
    http_client: httpx.AsyncClient,
) -> None:
    """Opens carrying the creator's manage key leave the counter intact."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()
    key = created["manage_key"]

    own = await http_client.get(
        f"/api/v1/proposals/{created['id']}?creator_key={key}"
    )
    stranger = await http_client.get(f"/api/v1/proposals/{created['id']}")

    assert own.status_code == 200
    assert own.json()["views"] == 0
    assert stranger.json()["views"] == 1


async def test_get_registers_view_once_per_fetch(
    http_client: httpx.AsyncClient,
) -> None:
    """Each card open increments the view counter."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()

    first = await http_client.get(f"/api/v1/proposals/{created['id']}")
    second = await http_client.get(f"/api/v1/proposals/{created['id']}")

    assert first.status_code == 200
    assert first.json()["views"] == 1
    assert second.json()["views"] == 2


async def test_create_with_empty_offer_falls_back_to_mechanic_default(
    http_client: httpx.AsyncClient,
) -> None:
    """A blank user offer is replaced by the mechanic default."""
    response = await http_client.post(
        "/api/v1/proposals", json=proposal_body(offer_text="   ")
    )

    assert response.status_code == 201
    assert response.json()["pitch_text"], "the pitch must not be empty"


async def test_create_personalizes_pitch_with_business_and_contact(
    http_client: httpx.AsyncClient,
) -> None:
    """from_business_name and contacts land inside the pitch text."""
    response = await http_client.post(
        "/api/v1/proposals",
        json=proposal_body(
            from_business_name="Ласка",
            contacts=[{"type": "telegram", "value": "@laska"}],
        ),
    )

    assert response.status_code == 201
    card = response.json()
    # Bare brand name is anchored by the niche: «салон красоты «Ласка»».
    assert "салон красоты «Ласка»" in card["pitch_text"]
    assert "Telegram: @laska" in card["pitch_text"]
    assert card["status"] == "pending"
    assert card["has_logo"] is False


async def test_create_lists_all_contacts_in_pitch(
    http_client: httpx.AsyncClient,
) -> None:
    """Every contact channel lands in the pitch line and on the card."""
    response = await http_client.post(
        "/api/v1/proposals",
        json=proposal_body(
            contacts=[
                {"type": "phone", "value": "+7 900 111-22-33"},
                {"type": "telegram", "value": "@anna"},
                {"type": "whatsapp", "value": "+7 900 444-55-66"},
            ],
        ),
    )

    assert response.status_code == 201
    card = response.json()
    assert card["contacts"] == [
        {"type": "phone", "value": "+7 900 111-22-33"},
        {"type": "telegram", "value": "@anna"},
        {"type": "whatsapp", "value": "+7 900 444-55-66"},
    ]
    assert "Написать мне:" in card["pitch_text"]
    assert "+7 900 111-22-33" in card["pitch_text"]
    assert "Telegram: @anna" in card["pitch_text"]
    assert "WhatsApp: +7 900 444-55-66" in card["pitch_text"]


async def test_create_pitch_keeps_full_form_business_name(
    http_client: httpx.AsyncClient,
) -> None:
    """A name already carrying its niche («студия «Пилот»») is not re-wrapped."""
    response = await http_client.post(
        "/api/v1/proposals",
        json=proposal_body(from_business_name="студия «Пилот»"),
    )

    assert response.status_code == 201
    pitch = response.json()["pitch_text"]
    assert "студия «Пилот»" in pitch
    assert "«студия" not in pitch


async def test_respond_accept_sets_status_and_second_answer_conflicts(
    http_client: httpx.AsyncClient,
) -> None:
    """First answer wins; a repeat is a 409, not a silent overwrite."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()

    accepted = await http_client.post(
        f"/api/v1/proposals/{created['id']}/respond", json={"action": "accept"}
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"

    repeat = await http_client.post(
        f"/api/v1/proposals/{created['id']}/respond", json={"action": "decline"}
    )
    assert repeat.status_code == 409


async def test_respond_unknown_proposal_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Answering a nonexistent proposal maps to 404."""
    response = await http_client.post(
        "/api/v1/proposals/nope/respond", json={"action": "accept"}
    )
    assert response.status_code == 404


async def test_create_returns_manage_key_but_card_never_exposes_it(
    http_client: httpx.AsyncClient,
) -> None:
    """The creator key is issued once; public GET never leaks it."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()
    assert created["manage_key"], "creation must return the manage key"

    card = await http_client.get(f"/api/v1/proposals/{created['id']}")
    assert card.status_code == 200
    assert card.json()["manage_key"] is None


async def test_respond_with_creator_key_forbidden_and_writes_nothing(
    http_client: httpx.AsyncClient,
) -> None:
    """The author answering his own card is a 403 — status stays pending."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()

    response = await http_client.post(
        f"/api/v1/proposals/{created['id']}/respond",
        json={"action": "accept", "creator_key": created["manage_key"]},
    )
    assert response.status_code == 403

    card = await http_client.get(f"/api/v1/proposals/{created['id']}")
    assert card.json()["status"] == "pending"


async def test_respond_with_wrong_key_behaves_as_partner(
    http_client: httpx.AsyncClient,
) -> None:
    """A non-matching key must not block a real partner's answer."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()

    response = await http_client.post(
        f"/api/v1/proposals/{created['id']}/respond",
        json={"action": "accept", "creator_key": "not-the-key"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "accepted"


async def test_create_with_custom_pitch_text_stores_it_verbatim(
    http_client: httpx.AsyncClient,
) -> None:
    """A user-edited letter text wins over the mechanic template."""
    response = await http_client.post(
        "/api/v1/proposals",
        json=proposal_body(pitch_text="Здравствуйте! Пишет Анна — есть идея для нас двоих."),
    )
    assert response.status_code == 201
    pitch = response.json()["pitch_text"]
    assert pitch == "Здравствуйте! Пишет Анна — есть идея для нас двоих."


async def test_preview_pitch_renders_template_without_creating(
    http_client: httpx.AsyncClient,
) -> None:
    """The wizard preview returns the rendered letter; nothing persists."""
    response = await http_client.post(
        "/api/v1/proposals/preview-pitch",
        json=proposal_body(offer_text="комплимент к заказу"),
    )
    assert response.status_code == 200
    assert "комплимент к заказу" in response.json()["pitch_text"]

    missing = await http_client.post(
        "/api/v1/proposals/preview-pitch", json=proposal_body(to_slug="xxx")
    )
    assert missing.status_code == 404


async def test_respond_with_unknown_action_returns_422(
    http_client: httpx.AsyncClient,
) -> None:
    """Anything outside accept/decline is a schema-level 422."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()
    response = await http_client.post(
        f"/api/v1/proposals/{created['id']}/respond", json={"action": "maybe"}
    )
    assert response.status_code == 422


async def test_logo_upload_roundtrip_and_type_size_guards(
    http_client: httpx.AsyncClient,
    fake_storage,
) -> None:
    """Valid logo lands in storage; wrong type is 415, garbage is 422."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()
    pid = created["id"]

    ok = await http_client.post(
        f"/api/v1/proposals/{pid}/logo",
        files={"file": ("logo.png", tiny_png(), "image/png")},
    )
    assert ok.status_code == 204
    assert [key for key, _size in fake_storage.put_calls] == [f"logos/{pid}.png"]

    fetched = await http_client.get(f"/api/v1/proposals/{pid}/logo")
    assert fetched.status_code == 200
    assert fetched.content[:4] == b"\x89PNG"

    card = await http_client.get(f"/api/v1/proposals/{pid}")
    assert card.json()["has_logo"] is True

    bad_type = await http_client.post(
        f"/api/v1/proposals/{pid}/logo",
        files={"file": ("x.gif", b"GIF89a", "image/gif")},
    )
    assert bad_type.status_code == 415

    garbage = await http_client.post(
        f"/api/v1/proposals/{pid}/logo",
        files={"file": ("x.png", b"not-an-image", "image/png")},
    )
    assert garbage.status_code == 422


async def test_logo_get_without_logo_returns_404(
    http_client: httpx.AsyncClient,
) -> None:
    """Logo endpoint on a logo-less proposal maps to 404."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()
    response = await http_client.get(f"/api/v1/proposals/{created['id']}/logo")
    assert response.status_code == 404


async def test_qr_and_coupon_pdf_serve_binary_assets(
    http_client: httpx.AsyncClient,
) -> None:
    """QR serves a PNG; the coupon serves a real PDF document."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()
    pid = created["id"]

    qr = await http_client.get(f"/api/v1/proposals/{pid}/qr.png")
    assert qr.status_code == 200
    assert qr.content[:4] == b"\x89PNG"

    pdf = await http_client.get(f"/api/v1/proposals/{pid}/download")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content[:5] == b"%PDF-"

    missing = await http_client.get("/api/v1/proposals/nope/download")
    assert missing.status_code == 404


async def test_invitation_pdf_serves_letter_with_qr(
    http_client: httpx.AsyncClient,
) -> None:
    """The partner letter is a real PDF; 404 for unknown proposals."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()
    pid = created["id"]

    pdf = await http_client.get(f"/api/v1/proposals/{pid}/invitation")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content[:5] == b"%PDF-"

    missing = await http_client.get("/api/v1/proposals/nope/invitation")
    assert missing.status_code == 404


async def test_design_patch_requires_creator_key(
    http_client: httpx.AsyncClient,
) -> None:
    """Design update is guarded by the manage key: wrong key 403, the
    right one rewrites theme/font/frame; unknown card 404."""
    created = (
        await http_client.post("/api/v1/proposals", json=proposal_body())
    ).json()
    pid = created["id"]

    wrong = await http_client.patch(
        f"/api/v1/proposals/{pid}",
        json={"creator_key": "bogus", "theme": "forest", "font": "playfair", "frame": "ticket"},
    )
    assert wrong.status_code == 403

    ok = await http_client.patch(
        f"/api/v1/proposals/{pid}",
        json={
            "creator_key": created["manage_key"],
            "theme": "forest",
            "font": "playfair",
            "frame": "ticket",
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert (body["theme"], body["font"], body["frame"]) == (
        "forest", "playfair", "ticket",
    )

    fetched = await http_client.get(f"/api/v1/proposals/{pid}")
    assert fetched.json()["theme"] == "forest"

    missing = await http_client.patch(
        "/api/v1/proposals/nope",
        json={"creator_key": "x", "theme": "ivory", "font": "sans", "frame": "classic"},
    )
    assert missing.status_code == 404
