"""Wiring factories: actions and router over scripted doubles."""

from app.bots.telegram.actions.callbacks.router import CallbackRouter
from app.bots.telegram.actions.commands.tracking import TrackingHandler
from app.bots.telegram.rendering.tracking import TrackingRenderer
from tests.bots.telegram.helpers.doubles import (
    FakeTrackingContext,
    FakeTrackingService,
)

# Chat id shared by bot-layer tests.
CHAT_ID = 99001


def tracking_handler(service: FakeTrackingService) -> TrackingHandler:
    """Wire the tracking action over the scripted context.

    Args:
        service: Scripted tracking boundary.

    Returns:
        Ready TrackingHandler.
    """
    return TrackingHandler(FakeTrackingContext(service), TrackingRenderer())


def callback_router(service: FakeTrackingService) -> CallbackRouter:
    """Wire the callback router over the scripted context.

    Args:
        service: Scripted tracking boundary.

    Returns:
        Ready CallbackRouter.
    """
    return CallbackRouter(tracking_handler(service))
