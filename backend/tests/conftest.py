from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Environment, Settings
from app.main import create_app

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "postgresql+asyncpg://app:app@localhost:5432/app_test")


def make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "env": Environment.test,
        "database_url": TEST_DATABASE_URL,
        "log_json": True,
        "frontend_dist_dir": "/nonexistent",
        "scheduler_enabled": False,
        "demo_family": False,
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[call-arg]


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


# ---------------------------------------------------------------- интеграционные тесты с PostgreSQL
#
# Миграции применяются владельцем (как в проде — через DIRECT_DATABASE_URL), а приложение
# подключается ролью app_backend: все API-тесты идут через настоящие RLS-политики.

import subprocess  # noqa: E402
import sys  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from datetime import UTC, datetime, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from app.services.telegram import FakeTelegram  # noqa: E402

BACKEND = Path(__file__).resolve().parent.parent
BOT_TOKEN = "123456:TEST-token"
APP_ROLE_PASSWORD = "app_backend_test_only"  # только локальная/CI тестовая база


def _app_url() -> str:
    head, _, tail = TEST_DATABASE_URL.partition("://")
    _, _, host = tail.partition("@")
    return f"{head}://app_backend:{APP_ROLE_PASSWORD}@{host}"


@pytest.fixture(scope="session")
def migrated_db() -> str:
    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL, "ENV": "test"}
    env.pop("DIRECT_DATABASE_URL", None)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True,
                   capture_output=True)

    async def prepare() -> None:
        engine = create_async_engine(TEST_DATABASE_URL)
        async with engine.begin() as conn:
            await conn.execute(text(f"ALTER ROLE app_backend LOGIN PASSWORD '{APP_ROLE_PASSWORD}'"))
        await engine.dispose()

    import asyncio

    asyncio.run(prepare())
    return _app_url()


TABLES = ("families", "processed_updates", "audit_log", "scheduler_state", "clinics", "staff")


async def truncate() -> None:
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
    await engine.dispose()


@dataclass
class Clock:
    now: datetime

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kw: float) -> None:
        self.now += timedelta(**kw)


@dataclass
class Env:
    client: AsyncClient
    app: object
    clock: Clock
    tg: FakeTelegram


@pytest.fixture
async def env(migrated_db: str) -> AsyncIterator[Env]:
    await truncate()
    settings = make_settings(database_url=migrated_db, telegram_bot_token=BOT_TOKEN,
                             telegram_webhook_secret="w" * 40, jwt_secret="j" * 40, rate_limit_enabled=False,
                             bot_username="umutpa_bot", miniapp_short_name="app",
                             db_disable_prepared_statements=True)
    app = create_app(settings)
    clock = Clock(datetime(2026, 12, 7, 4, 0, tzinfo=UTC))  # понедельник, 09:00 в Алматы (UTC+5)
    app.state.clock = clock
    tg = FakeTelegram()
    app.state.telegram_override = tg
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield Env(c, app, clock, tg)
