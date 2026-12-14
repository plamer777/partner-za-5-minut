"""LinkResolver bot links: a dead bot must not be advertised."""

from app.services.resolvers.link_resolver import LinkResolver


def test_bot_link_builds_deep_link() -> None:
    """Track code rides the /start payload of the deep link."""
    links = LinkResolver(None, bot_username="some_bot")
    assert links.bot_link("abc123") == "https://t.me/some_bot?start=trk_abc123"


def test_disable_bot_hides_links() -> None:
    """After disable_bot every bot_link resolves to None."""
    links = LinkResolver(None, bot_username="some_bot")
    links.disable_bot()
    assert links.bot_link("abc123") is None
