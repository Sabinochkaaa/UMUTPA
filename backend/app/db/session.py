"""Подключение к PostgreSQL (Supabase через Supavisor) и сессия на запрос.

- Запросы API идут через transaction pooler: prepared statements отключены
  (statement_cache_size=0 у asyncpg, prepared_statement_cache_size=0 у SQLAlchemy),
  а имена стейтментов уникальны — иначе Supavisor/PgBouncer путает их между клиентами.
- TLS обязателен в staging/production; с DB_SSL_ROOT_CERT — проверка сертификата (verify-full).
- Таймаут запроса задаётся на стороне клиента (command_timeout) и ролью в БД (миграция).
"""

from __future__ import annotations

import ssl
import uuid
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings


def _ssl_arg(settings: Settings) -> ssl.SSLContext | str | None:
    if not settings.ssl_required:
        return None
    if settings.db_ssl_root_cert:
        ctx = ssl.create_default_context(cafile=settings.db_ssl_root_cert)
        ctx.check_hostname = True
        ctx.verify_mode = ssl.CERT_REQUIRED
        return ctx
    return "require"


def connect_args(settings: Settings) -> dict[str, Any]:
    args: dict[str, Any] = {"command_timeout": settings.db_statement_timeout_ms / 1000}
    if settings.db_disable_prepared_statements:
        args["statement_cache_size"] = 0
        args["prepared_statement_cache_size"] = 0
        args["prepared_statement_name_func"] = lambda: f"__asyncpg_{uuid.uuid4().hex}__"
    ssl_arg = _ssl_arg(settings)
    if ssl_arg is not None:
        args["ssl"] = ssl_arg
    return args


def create_engine(settings: Settings, *, url: str | None = None) -> AsyncEngine:
    return create_async_engine(
        url or str(settings.database_url),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args=connect_args(settings),
    )


class Database:
    """Один engine на процесс; создаётся в lifespan, закрывается при graceful shutdown."""

    def __init__(self, settings: Settings) -> None:
        self.engine = create_engine(settings)
        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False, autoflush=False)

    async def ping(self) -> None:
        async with self.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    async def session(self) -> AsyncIterator[AsyncSession]:
        """Unit of work: одна транзакция на запрос, commit при успехе, rollback при ошибке."""
        async with self.sessionmaker() as session, session.begin():
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()


async def scope_family(session: AsyncSession, family_id: int) -> None:
    """RLS: в этой транзакции видны только строки семьи (SET LOCAL, совместимо с pooler)."""
    await session.execute(text("SELECT set_config('app.family_id', :f, true)"), {"f": str(int(family_id))})


async def scope_system(session: AsyncSession) -> None:
    """RLS: системный контекст (планировщик, бот, экран пожилого после проверки токена)."""
    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
