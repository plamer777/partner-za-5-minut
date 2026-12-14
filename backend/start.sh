#!/usr/bin/env bash
# All-in-one process launcher for single-service deploys (e.g. Render free
# tier): migrations and the HTTP app plus the Celery worker/beat inside one
# container. The app runs in the foreground — its exit restarts everything.
set -euo pipefail

alembic upgrade head
python -m app.seed

celery -A app.tasks.celery_app worker --loglevel=info --concurrency=1 &
celery -A app.tasks.celery_app beat --loglevel=info -s /tmp/celerybeat-schedule &

exec python main.py
