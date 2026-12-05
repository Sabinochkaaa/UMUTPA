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
from app.core.logging import get_logger

log = get_logger("db")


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
        self.app_role = settings.db_set_role  # проверено регулярным выражением в настройках
        self.rls_active = False  # True — запросы идут ролью с RLS (через SET LOCAL ROLE или напрямую)
        self._switch_role = False

    async def init_role(self) -> bool:
        """Проверить, что запросы пойдут ролью с RLS. Ошибка не роняет сервис: видна в логах и /health/ready."""
        if not self.app_role:
            return False
        try:
            async with self.engine.connect() as conn, conn.begin():
                user = (await conn.execute(text("SELECT current_user"))).scalar()
                if user != self.app_role:
                    await conn.execute(text(f'SET LOCAL ROLE "{self.app_role}"'))
                    self._switch_role = True
                bypass = (await conn.execute(text(
                    "SELECT rolbypassrls OR rolsuper FROM pg_roles WHERE rolname = current_user"))).scalar()
        except Exception as exc:  # noqa: BLE001
            log.error("db_app_role_unavailable", role=self.app_role, error=type(exc).__name__)
            self._switch_role = False
            return False
        self.rls_active = not bypass
        log.info("db_app_role", role=self.app_role, switched=self._switch_role, rls=self.rls_active)
        return self.rls_active

    async def ping(self) -> None:
        async with self.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    async def session(self) -> AsyncIterator[AsyncSession]:
        """Unit of work: одна транзакция на запрос, commit при успехе, rollback при ошибке."""
        async with self.sessionmaker() as session, session.begin():
            if self._switch_role:
                await session.execute(text(f'SET LOCAL ROLE "{self.app_role}"'))
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()


async def scope_family(session: AsyncSession, family_id: int) -> None:
    """RLS: в этой транзакции видны только строки семьи (SET LOCAL, совместимо с pooler)."""
    await session.execute(text("SELECT set_config('app.family_id', :f, true)"), {"f": str(int(family_id))})


async def scope_system(session: AsyncSession) -> None:
    """RLS: системный контекст (планировщик, бот, экран пожилого после проверки токена)."""
    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))


async def scope_clinic(session: AsyncSession, clinic_id: int) -> None:
    """RLS: сотрудник поликлиники или врач — своя поликлиника и её список пациентов."""
    await session.execute(text("SELECT set_config('app.clinic_id', :c, true)"), {"c": str(int(clinic_id))})


async def scope_staff(session: AsyncSession, staff_id: int) -> None:
    """Кто действует: для политики журнала аудита (сотрудник видит свои записи)."""
    await session.execute(text("SELECT set_config('app.staff_id', :s, true)"), {"s": str(int(staff_id))})


async def scope_volunteer(session: AsyncSession, staff_id: int) -> None:
    """RLS: волонтёр — свой профиль, свои связи с семьями, открытые просьбы о помощи."""
    await session.execute(text("SELECT set_config('app.volunteer_id', :v, true)"), {"v": str(int(staff_id))})
