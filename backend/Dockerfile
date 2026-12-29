# syntax=docker/dockerfile:1
# The Pravesh API and worker image (D-066): one image, two commands.
#   docker build -t pravesh-api backend
# Stage 1 installs the locked dependencies with uv; stage 2 is a slim runtime that runs as
# a non-root user and has no build tools, no uv and no dev dependencies.

ARG PYTHON_VERSION=3.14

FROM python:${PYTHON_VERSION}-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY start.sh ./start.sh
# Compile the app's own code now (the dependencies already are, UV_COMPILE_BYTECODE): with
# PYTHONDONTWRITEBYTECODE nothing is cached at runtime, and at 0.1 CPU compiling on every
# start costs many seconds (Milestone 14, D-085).
RUN python -m compileall -q app migrations

FROM python:${PYTHON_VERSION}-slim AS runtime
RUN groupadd --system --gid 10001 pravesh \
    && useradd --system --uid 10001 --gid pravesh --home-dir /app --no-create-home pravesh \
    && mkdir -p /data/media \
    && chown pravesh:pravesh /data/media
WORKDIR /app
COPY --from=build --chown=pravesh:pravesh /app /app
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MEDIA_ROOT=/data/media \
    EMAIL_OUTBOX_DIR=/tmp/outbox
USER pravesh
EXPOSE 8000

# From inside the container (127.0.0.1, no proxy header) health shows the database and Redis,
# and answers 503 when either is down, which marks the container unhealthy.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]

# Only Caddy can reach port 8000 (it isn't published), so the proxy headers it sets are
# trusted from any address on the internal network.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*", "--workers", "2", "--no-server-header"]
