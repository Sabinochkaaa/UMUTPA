"""Точка входа FastAPI: API, webhook бота, health и собранный фронтенд с одного домена.

Запуск: `uvicorn app.main:app --workers 1` — ровно один воркер, иначе планировщик
выполнит задачи несколько раз (плюс advisory lock на случай двух инстансов при деплое).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api import health
from app.api.routes import auth, cabinet, calendar, care, elder, ops, pro
from app.core.config import Settings, get_settings
from app.core.crypto import configure_cipher
from app.core.errors import error_body, register_error_handlers
from app.core.http_security import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.core.ratelimit import SlidingWindowLimiter
from app.core.sentry import init_sentry
from app.db.session import Database
from app.services.bot import Bot
from app.services.context import utcnow
from app.services.mailer import make_mailer
from app.services.media import Media
from app.services.scheduler import Scheduler
from app.services.storage import MemoryStorage, Storage, SupabaseStorage
from app.services.telegram import BotApi, Telegram
from app.services.tokens import JwtService
from app.services.tts import set_media_sink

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


def _make_telegram(settings: Settings) -> Telegram | None:
    if settings.telegram_bot_token is None:
        return None
    return BotApi(settings.telegram_bot_token.get_secret_value())


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json=settings.log_json)
    init_sentry(settings)

    configure_cipher(settings.encryption_keys)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db = Database(settings)
        try:
            await app.state.db.init_role()
        except Exception as exc:  # noqa: BLE001 — база недоступна на старте: /health/ready покажет
            log.error("db_init_role_failed", error=type(exc).__name__)
        app.state.storage = _make_storage(settings)
        if isinstance(app.state.storage, SupabaseStorage):
            await app.state.storage.ensure_bucket()
        app.state.media = Media(app.state.storage)
        set_media_sink(app.state.media.tts_sink())
        telegram: Telegram | None = app.state.telegram_override or _make_telegram(settings)
        app.state.telegram = telegram
        app.state.bot = (Bot(settings, app.state.db, app.state.media, telegram, app.state.rate_limiter,
                             app.state.clock) if telegram is not None else None)
        if app.state.bot is not None and settings.telegram_setup:
            try:
                await app.state.bot.setup()
            except Exception as exc:  # noqa: BLE001 — Telegram недоступен: сервис всё равно стартует, webhook уже был
                log.error("telegram_setup_failed", error=type(exc).__name__)
        if settings.seed_demo or settings.demo_family:
            from scripts.seed_demo import seed, seed_volunteer

            try:
                await seed(app.state.db, settings, allow_production=settings.demo_family)
                await seed_volunteer(app.state.db, settings)
            except Exception as exc:  # noqa: BLE001 — демо не должно мешать запуску сервиса
                log.error("demo_seed_failed", error=type(exc).__name__)
        app.state.mailer = app.state.mailer_override or make_mailer(settings)
        scheduler = (Scheduler(settings, app.state.db, telegram, app.state.clock, app.state.mailer)
                     if settings.scheduler_enabled else None)
        if scheduler is not None:
            scheduler.start()
        app.state.scheduler = scheduler
        log.info("startup", env=settings.env.value, version=settings.app_version[:12])
        try:
            yield
        finally:
            # Graceful shutdown: uvicorn уже перестал принимать запросы и дождался текущих.
            if scheduler is not None:
                await scheduler.stop()
            set_media_sink(None)
            if telegram is not None:
                await telegram.aclose()
            await app.state.storage.aclose()
            if app.state.mailer is not None:
                await app.state.mailer.aclose()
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
    app.state.clock = utcnow
    app.state.telegram_override = None  # тесты подставляют FakeTelegram
    app.state.mailer_override = None  # тесты подставляют LogMailer

    register_error_handlers(app)
    # Порядок: последний добавленный — внешний. Request-id → заголовки → лимит тела → приложение.
    app.add_middleware(BodySizeLimitMiddleware, default_limit=settings.max_body_bytes,
                       upload_limit=settings.max_upload_bytes)
    app.add_middleware(SecurityHeadersMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(cabinet.router)
    app.include_router(elder.router)
    app.include_router(ops.router)
    app.include_router(calendar.router)
    app.include_router(care.router)
    app.include_router(pro.router)

    @app.get("/media/_dev/{key:path}", include_in_schema=False, response_model=None)
    async def dev_media(key: str, request: Request) -> Response:
        # Локальная разработка: файлы из MemoryStorage. С Supabase Storage (staging/production) — всегда 404.
        storage = request.app.state.storage
        obj = storage.objects.get(key) if isinstance(storage, MemoryStorage) else None
        if obj is None:
            return JSONResponse(error_body(404, "not_found", "Не найдено"), status_code=404)
        return Response(obj[0], media_type=obj[1])

    _mount_frontend(app, Path(settings.frontend_dist_dir))
    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn app.main:app`: приложение создаётся лениво, чтобы импорт модуля
    # в тестах и скриптах не требовал полного окружения.
    if name == "app":
        return create_app()
    raise AttributeError(name)
