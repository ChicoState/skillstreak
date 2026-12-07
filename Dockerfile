# syntax=docker/dockerfile:1
FROM python:3.14.7-slim-bookworm AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /build

COPY requirements.runtime.txt ./
RUN python -m pip install --prefix=/install --requirement requirements.runtime.txt

FROM python:3.14.7-slim-bookworm AS development

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src
WORKDIR /app

COPY requirements.txt ./
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libatomic1 passwd \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --requirement requirements.txt \
    && python -m playwright install --with-deps chromium \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --create-home app
COPY --chown=app:app . .
USER app

FROM python:3.14.7-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PATH=/usr/local/bin:$PATH
WORKDIR /app

RUN python -m pip install --no-cache-dir "pip==26.2.2" \
    && apt-get update \
    && apt-get upgrade --yes \
    && apt-get install --yes --no-install-recommends libpq5 passwd \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --create-home app
COPY --from=builder /install /usr/local
COPY --chown=app:app . .
RUN DJANGO_SETTINGS_MODULE=skillstreak.settings.production \
    DJANGO_SECRET_KEY=build-only-static-collection-key-not-used-at-runtime \
    ALLOWED_HOSTS=localhost \
    CSRF_TRUSTED_ORIGINS=https://localhost \
    DATABASE_URL=postgresql:///build?host=/tmp/build-postgres-socket \
    python manage.py collectstatic --noinput \
    && chown --recursive app:app /app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import os; from urllib.request import urlopen; urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8000\")}/healthz', timeout=2).read()"

CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-8000} skillstreak.wsgi:application"]
