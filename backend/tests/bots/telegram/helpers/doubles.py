"""Doubles for the bot's boundary: the tracking use case."""

from contextlib import AbstractAsyncContextManager, asynccontextmanager

from app.schemas.tracking import TrackedCard


class FakeTrackingService:
    """Scripted TrackingService: a code→card map and a call log."""

    def __init__(self) -> None:
        """Start with empty subscription state."""
        self.cards: dict[str, TrackedCard] = {}
        self.subscribed: list[tuple[int, str]] = []
        self.unsubscribed: list[tuple[int, str]] = []
        self.created_on: set[str] = set()

    async def subscribe(
        self, chat_id: int, code: str
    ) -> tuple[TrackedCard | None, bool]:
        """Mirror TrackingService.subscribe on the scripted map."""
        card = self.cards.get(code)
        if card is None:
            return None, False
        created = code not in self.created_on
        self.created_on.add(code)
        self.subscribed.append((chat_id, code))
        return card, created

    async def list_tracked(self, chat_id: int) -> list[TrackedCard]:
        """Cards scripted for this chat's subscriptions."""
        return [self.cards[c] for _, c in self.subscribed if _ == chat_id]

    async def status(self, chat_id: int, code: str) -> TrackedCard | None:
        """Scripted card when this chat subscribed to the code."""
        if (chat_id, code) in self.subscribed and code not in {
            c for _, c in self.unsubscribed
        }:
            return self.cards.get(code)
        return None

    async def unsubscribe(self, chat_id: int, code: str) -> bool:
        """Drop the scripted subscription."""
        if (chat_id, code) not in self.subscribed:
            return False
        self.unsubscribed.append((chat_id, code))
        return True


class FakeTrackingContext:
    """TrackingContext shape: scope factory + link helpers."""

    def __init__(self, service: FakeTrackingService) -> None:
        """Store the double and a fixed share base."""
        self._service = service
        from app.services.resolvers.link_resolver import LinkResolver
        self.links = LinkResolver(None)
        self.share_base = "http://localhost:8000"

    def tracking(self) -> AbstractAsyncContextManager[FakeTrackingService]:
        """Yield the scripted service."""
        @asynccontextmanager
        async def scope():
            yield self._service

        return scope()
