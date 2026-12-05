"""Alembic: миграции через прямое подключение / session pooler (DIRECT_DATABASE_URL).

Transaction pooler для DDL и advisory lock не подходит. Одновременный запуск
миграций двумя инстансами исключён advisory lock'ом на время миграции.
"""

from __future__ import annotations

import asyncio

from alembic import context
from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.db.session import connect_args

try:
    from app.db.base import Base

    target_metadata = Base.metadata
except ImportError:  # модели появятся на этапе 5
    target_metadata = None

MIGRATION_LOCK_ID = 727_001  # произвольная константа проекта

settings = get_settings()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True,
                      transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    args = connect_args(settings)
    engine = create_async_engine(settings.migrations_database_url, poolclass=pool.NullPool, connect_args=args)
    async with engine.connect() as conn:
        await conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": MIGRATION_LOCK_ID})
        await conn.commit()
        try:
            await conn.run_sync(do_run_migrations)
            await conn.commit()
        finally:
            await conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": MIGRATION_LOCK_ID})
            await conn.commit()
    await engine.dispose()


def run_migrations_offline() -> None:
    context.configure(url=settings.migrations_database_url, target_metadata=target_metadata,
                      literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
