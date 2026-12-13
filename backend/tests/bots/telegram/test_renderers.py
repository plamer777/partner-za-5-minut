"""Tracking renderer texts."""

from app.bots.telegram.rendering.tracking import TrackingRenderer
from tests.bots.telegram.helpers.builders import tracked_card


def test_status_renders_fields():
    text = TrackingRenderer().status(tracked_card(views=5, status="accepted"))
    assert "принято" in text
    assert "Просмотров: 5" in text


def test_list_renders_one_line_per_card():
    cards = [tracked_card(track_code="a"), tracked_card(track_code="b")]
    text = TrackingRenderer().list_cards(cards)
    assert text.count("•") == 2


def test_unknown_code_text():
    assert "не найдена" in TrackingRenderer().unknown_code()
