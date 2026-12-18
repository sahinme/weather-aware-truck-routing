# syntax=docker/dockerfile:1

# ---- 1. Build the React app ---------------------------------------------------
FROM node:22-slim AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Python runtime: Django API + the built SPA on one origin ------------------
FROM python:3.12-slim AS app
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    DJANGO_DEBUG=false \
    FRONTEND_DIST=/app/frontend/dist \
    PORT=8000

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
COPY --from=web /app/frontend/dist /app/frontend/dist
# Pre-compress the bundle (gzip + brotli) so WhiteNoise serves it compressed.
RUN python -m whitenoise.compress -q /app/frontend/dist

RUN useradd --create-home --uid 10001 app
USER app
EXPOSE 8000

# Requests are I/O bound (routing + weather APIs), so threads give cheap concurrency.
CMD gunicorn config.wsgi:application \
    --bind 0.0.0.0:${PORT} \
    --workers ${WEB_CONCURRENCY:-2} \
    --threads ${GUNICORN_THREADS:-8} \
    --timeout 90 \
    --access-logfile -
