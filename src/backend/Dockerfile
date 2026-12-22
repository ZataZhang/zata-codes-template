# -----------------------------------------------------------------------------
# Backend Dockerfile — FastAPI + uv + SQLAlchemy
# Single-stage build to avoid network issues with multi-stage apt-get.
# -----------------------------------------------------------------------------

FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

# Allow apt to route through a host-side HTTP proxy when the build network
# cannot reach deb.debian.org directly (e.g. corporate networks, GFW).
# Pass via `docker compose build --build-arg APT_PROXY=...` or leave empty
# in environments that already have direct outbound connectivity.
ARG APT_PROXY=
RUN if [ -n "$APT_PROXY" ]; then \
        printf 'Acquire::http::Proxy "%s";\nAcquire::https::Proxy "%s";\n' \
            "$APT_PROXY" "$APT_PROXY" > /etc/apt/apt.conf.d/99proxy; \
    fi

WORKDIR /app

# Install system dependencies, uv, and Python packages in one layer
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && curl -LsSf https://astral.sh/uv/install.sh | sh \
    && mv /root/.local/bin/uv /usr/local/bin/uv

# Copy dependency manifests first (maximises Docker layer caching).
# config.toml is read at runtime by backend.infrastructure.config.settings
# (provider registry) so it must land in the image too.
ARG UV_LOCK_FILE=uv.lock
COPY pyproject.toml uv.lock config.toml ./

# Copy the host and local OIDC package before `uv sync`; the root dependency
# resolves `zata-oidc` from this workspace path while building the image.
COPY src ./src
COPY packages ./packages

# Create a virtual environment and install production dependencies, including
# the Nacos client used when NACOS_SERVER_ADDR is configured.
RUN --mount=type=bind,source=${UV_LOCK_FILE},target=/tmp/uv.lock,readonly \
    --mount=type=cache,id=zata-codes-template-uv,target=/root/.cache/uv,sharing=locked \
    if [ "$UV_LOCK_FILE" != "uv.lock" ]; then cp /tmp/uv.lock ./uv.lock; fi \
    && UV_CONCURRENT_DOWNLOADS=4 uv sync --frozen --no-dev

# Create a non-root user for security
RUN groupadd -r appgroup && useradd -r -g appgroup appuser

# Copy Alembic configuration and migrations
COPY alembic.ini ./
COPY alembic ./alembic
COPY scripts/shared/testing/ci_local.py ./scripts/shared/testing/ci_local.py
RUN /app/.venv/bin/python scripts/shared/testing/ci_local.py --alembic-only

# Ensure the runtime mount points exist so Docker named volumes inherit the
# correct ownership when mounted at runtime. Both paths derive from
# ``base_dir`` (= /app, because the code lives in /app/src): the application
# writes /app/logs/app.log (see infrastructure/config/settings.py) and /app/data
# is the convention for persisted runtime state. A mount point missing from the
# image is created by the Docker daemon as root:root, which the non-root
# appuser cannot write to — the volume then silently stays empty.
RUN mkdir -p /app/logs /app/data

# Set ownership
RUN chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

# Run migrations then start uvicorn.
CMD ["sh", "src/backend/scripts/start.sh"]
