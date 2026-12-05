"""Владелец базы может переключаться в роль app_backend (SET ROLE).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05

Когда сервер подключается владельцем (одна строка подключения Supabase), он в каждой
транзакции делает `SET LOCAL ROLE app_backend` — и RLS-политики снова работают, хотя
отдельный пароль для app_backend не заведён. В PostgreSQL 16+ для SET ROLE нужно
членство с опцией SET; в 15 и раньше достаточно членства. Ошибка прав не ломает
миграцию: сервер на старте проверит SET ROLE и сообщит в логах и /health/ready.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backend')
         AND current_user <> 'app_backend' THEN
        BEGIN
          IF current_setting('server_version_num')::int >= 160000 THEN
            EXECUTE format('GRANT app_backend TO %I WITH INHERIT FALSE, SET TRUE', current_user);
          ELSE
            EXECUTE format('GRANT app_backend TO %I', current_user);
          END IF;
        EXCEPTION WHEN insufficient_privilege THEN
          RAISE NOTICE 'cannot grant app_backend to %: SET ROLE stays off', current_user;
        END;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("""
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backend') AND current_user <> 'app_backend' THEN
        BEGIN
          EXECUTE format('REVOKE app_backend FROM %I', current_user);
        EXCEPTION WHEN insufficient_privilege OR undefined_object THEN
          NULL;
        END;
      END IF;
    END $$;
    """)
