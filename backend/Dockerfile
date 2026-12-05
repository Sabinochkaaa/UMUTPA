# syntax=docker/dockerfile:1.7
# Сборка из корня репозитория: docker build -f backend/Dockerfile .
# Один образ: API + собранный фронтенд, раздаются с одного домена (ТЗ, «Один домен»).

ARG PYTHON_VERSION=3.12
ARG NODE_VERSION=22

# ---------- 1. Фронтенд (Vue + Vite) ----------
FROM node:${NODE_VERSION}-slim AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
# Необязательный секрет ca_bundle — только для сборки за корпоративным TLS-прокси; в образ не попадает.
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -f /run/secrets/ca_bundle ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca_bundle; fi; \
    npm ci --no-audit --no-fund
COPY frontend/ ./
# В образе всегда реальный API, не mock.
# BOT_USERNAME — публичное имя бота (не секрет) для ссылок t.me/<bot> во фронтенде.
# Railway передаёт переменные сервиса в сборку как build args, если они объявлены через ARG.
ARG BOT_USERNAME=
ENV VITE_API_MOCK=0 VITE_BOT_USERNAME=$BOT_USERNAME
RUN npm run build

# ---------- 2. Python-зависимости по lock-файлу с хешами ----------
FROM python:${PYTHON_VERSION}-slim AS deps
ARG UV_VERSION=0.13.13
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /build
COPY backend/pyproject.toml backend/uv.lock ./
# --frozen: ровно то, что в uv.lock (с хешами); --no-dev: без pytest/ruff/mypy в проде.
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -f /run/secrets/ca_bundle ]; then export PIP_CERT=/run/secrets/ca_bundle SSL_CERT_FILE=/run/secrets/ca_bundle; fi; \
    pip install --no-cache-dir "uv==${UV_VERSION}" \
 && uv sync --frozen --no-dev --no-install-project \
 && pip uninstall -y uv

# ---------- 3. Runtime ----------
FROM python:${PYTHON_VERSION}-slim AS runtime
# tzdata: свежая база часовых поясов (Казахстан с 2024 года живёт по UTC+5).
# upgrade: исправления безопасности Debian, вышедшие после сборки базового образа.
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get install -y --no-install-recommends tzdata \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONFAULTHANDLER=1 \
    FRONTEND_DIST_DIR=/app/static \
    PORT=8000

WORKDIR /app
COPY --from=deps /opt/venv /opt/venv
COPY --chown=root:root backend/app ./app
COPY --chown=root:root backend/alembic.ini ./alembic.ini
COPY --chown=root:root backend/alembic ./alembic
COPY --chown=root:root backend/scripts ./scripts
COPY --from=frontend --chown=root:root /src/dist ./static

# Код принадлежит root и только читается; процесс работает от непривилегированного пользователя.
USER app:app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import os,urllib.request,sys; sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health/live', timeout=2).status==200 else 1)"]

# Один воркер: планировщик внутри процесса. Graceful shutdown до 25 с (Railway ждёт SIGTERM → SIGKILL).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1 --proxy-headers --forwarded-allow-ips='*' --timeout-graceful-shutdown 25 --no-server-header --no-access-log"]
