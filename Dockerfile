# syntax=docker/dockerfile:1

# --- Stage 1: dependencies -----------------------------------------------
# .venv собирается здесь; билд-кэш uv и toolchain в финал не попадают.
FROM python:3.12-slim AS deps

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# --- Stage 2: runtime -----------------------------------------------------
# Только .venv + код: ни uv, ни dev-группы.
FROM python:3.12-slim AS runtime

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FRONTEND_DIR=/app/frontend

WORKDIR /app

# WeasyPrint renders the coupon PDF: needs Pango + fontconfig shared libs.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 libpangoft2-1.0-0 libfontconfig1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --system --uid 10001 --home-dir /app appuser

COPY --from=deps /app/.venv /app/.venv
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini backend/main.py ./
COPY --chmod=0755 backend/start.sh ./start.sh
COPY frontend ./frontend

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"

# main.py читает API_HOST/API_PORT из settings — в compose API_HOST=0.0.0.0.
CMD ["python", "main.py"]

# --- Stage 3: test image ----------------------------------------------------
# Dev venv (pytest, testcontainers) поверх runtime-слоя с libpango.
FROM deps AS testdeps

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --group test

FROM runtime AS test

# `app` импортируется из /app/app; alembic.ini и migrations уже в runtime.
ENV PYTHONPATH=/app

COPY --from=testdeps /app/.venv /app/.venv
COPY pyproject.toml ./
COPY backend/tests ./tests

# tests/ лежит в корне образа: database.py ищет alembic.ini по parents[2] → /app.
# root нужен для записи в смонтированный docker.sock (testcontainers).
USER root
CMD ["pytest", "-x", "-q", "tests"]
