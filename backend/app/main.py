"""Точка входа FastAPI: API, webhook бота, health и собранный фронтенд с одного домена.

Запуск: `uvicorn app.main:app --workers 1` — ровно один воркер, иначе планировщик
выполнит задачи несколько раз (плюс advisory lock на случай двух инстансов при деплое).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import health
from app.core.config import Settings, get_settings
from app.core.errors import error_body, register_error_handlers
from app.core.http_security import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.core.ratelimit import SlidingWindowLimiter
from app.core.sentry import init_sentry
from app.db.session import Database
from app.services.storage import MemoryStorage, Storage, SupabaseStorage
from app.services.tokens import JwtService

log = get_logger("app")

# Префиксы, которые никогда не отдают index.html фронтенда.
BACKEND_PREFIXES = ("api/", "tg/", "health/", "media/", "docs", "redoc", "openapi.json")


def _mount_frontend(app: FastAPI, dist: Path) -> None:
    index = dist / "index.html"
    if not index.is_file():
        log.info("frontend_not_built", path=str(dist))
        return
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")
    root = dist.resolve()

    @app.get("/{full_path:path}", include_in_schema=False, response_model=None)
    async def spa(full_path: str) -> FileResponse | JSONResponse:
        if full_path.startswith(BACKEND_PREFIXES):
            return JSONResponse(error_body(404, "not_found", "Не найдено"), status_code=404)
        candidate = (root / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        # SPA: любые пути фронтенда (/app/..., /e/<token>) отдают index.html без кеша.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


def _make_storage(settings: Settings) -> Storage:
    if settings.supabase_url is not None and settings.supabase_service_key is not None:
        return SupabaseStorage(str(settings.supabase_url), settings.supabase_service_key.get_secret_value(),
                               settings.supabase_storage_bucket)
    return MemoryStorage()  # только вне staging/production: там Supabase обязателен (config)


def _make_jwt(settings: Settings) -> JwtService | None:
    if settings.jwt_secret is None:
        return None
    previous = settings.jwt_secret_previous.get_secret_value() if settings.jwt_secret_previous else None
    return JwtService(settings.jwt_secret.get_secret_value(), issuer=str(settings.public_base_url).rstrip("/"),
                      ttl=timedelta(seconds=settings.jwt_ttl_seconds), previous_secret=previous)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json=settings.log_json)
    init_sentry(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db = Database(settings)
        app.state.storage = _make_storage(settings)
        log.info("startup", env=settings.env.value, version=settings.app_version[:12])
        try:
            yield
        finally:
            # Graceful shutdown: uvicorn уже перестал принимать запросы и дождался текущих.
            await app.state.storage.aclose()
            await app.state.db.dispose()
            log.info("shutdown_complete")

    app = FastAPI(
        title="Umutpa API",
        version=settings.app_version,
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    app.state.rate_limiter = SlidingWindowLimiter()
    app.state.jwt = _make_jwt(settings)

    register_error_handlers(app)
    # Порядок: последний добавленный — внешний. Request-id → заголовки → лимит тела → приложение.
    app.add_middleware(BodySizeLimitMiddleware, default_limit=settings.max_body_bytes,
                       upload_limit=settings.max_upload_bytes)
    app.add_middleware(SecurityHeadersMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.router)

    _mount_frontend(app, Path(settings.frontend_dist_dir))
    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn app.main:app`: приложение создаётся лениво, чтобы импорт модуля
    # в тестах и скриптах не требовал полного окружения.
    if name == "app":
        return create_app()
    raise AttributeError(name)
