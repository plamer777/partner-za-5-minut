"""Celery app: broker config, beat schedule, boot-time enqueue."""

from celery import Celery
from celery.signals import worker_ready

from app.core.settings import settings

celery_app = Celery(
    "partner_finder",
    broker=settings.REDIS_URL,
    include=["app.tasks.colocation"],
)

celery_app.conf.update(
    timezone="UTC",
    beat_schedule={
        "refresh-colocations-daily": {
            "task": "partner_finder.refresh_colocations",
            "schedule": 24 * 60 * 60,
        },
    },
)


@worker_ready.connect
def enqueue_colocation_refresh(**_: object) -> None:
    """Queue a refresh on worker boot; the task itself is stale-guarded.

    Args:
        _: Signal kwargs (unused).
    """
    celery_app.send_task("partner_finder.refresh_colocations")
