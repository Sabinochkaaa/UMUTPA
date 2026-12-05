"""RLS на всех таблицах, отдельная роль приложения, закрытый доступ anon/authenticated.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05

- Роль app_backend (NOLOGIN; пароль и LOGIN включаются вручную, см. docs/runbook.md — секрет
  не должен попадать в git). Права: только DML на таблицы приложения, без DDL и без BYPASSRLS.
- RLS включён на всех таблицах. Политики для app_backend: строка видна, только если её family_id
  совпадает с app.family_id текущей транзакции (SET LOCAL при каждом запросе кабинета) или
  системный контекст (планировщик, бот, экран пожилого после проверки токена) выставил
  app.bypass_rls = 'on'. Это вторая линия защиты от IDOR после фильтров в репозиториях.
- Роли Supabase anon и authenticated (PostgREST/Data API) лишаются всех прав на схему public.
  Владелец таблиц (postgres) выполняет миграции и обходит RLS как владелец.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FAMILY_TABLES = ["relatives", "tasks", "events", "people_cards", "drafts", "phone_outages", "notifications"]
SYSTEM_TABLES = ["processed_updates", "scheduler_state", "audit_log"]
ALL_TABLES = ["families", *FAMILY_TABLES, *SYSTEM_TABLES]

BYPASS = "current_setting('app.bypass_rls', true) = 'on'"
FAMILY = "nullif(current_setting('app.family_id', true), '')::bigint"


def upgrade() -> None:
    op.execute("""
    DO $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backend') THEN
        IF (SELECT rolcreaterole OR rolsuper FROM pg_roles WHERE rolname = current_user) THEN
          CREATE ROLE app_backend NOLOGIN NOINHERIT NOBYPASSRLS;
        ELSE
          RAISE NOTICE 'app_backend not created: current role lacks CREATEROLE';
        END IF;
      END IF;
    END $$;
    """)

    for table in [*ALL_TABLES, "alembic_version"]:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")

    op.execute("""
    DO $$
    DECLARE t text;
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backend') THEN
        GRANT USAGE ON SCHEMA public TO app_backend;
        FOR t IN SELECT unnest(ARRAY[%s]) LOOP
          EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %%I TO app_backend', t);
        END LOOP;
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_backend;
        GRANT SELECT ON alembic_version TO app_backend;
        ALTER ROLE app_backend SET statement_timeout = '15s';
        ALTER ROLE app_backend SET idle_in_transaction_session_timeout = '30s';
      END IF;
    END $$;
    """ % ", ".join(f"'{t}'" for t in ALL_TABLES))

    op.execute(f"""
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backend') THEN
        CREATE POLICY family_isolation ON families FOR ALL TO app_backend
          USING ({BYPASS} OR id = {FAMILY}) WITH CHECK ({BYPASS} OR id = {FAMILY});
        {"".join(f'''
        CREATE POLICY family_isolation ON {t} FOR ALL TO app_backend
          USING ({BYPASS} OR family_id = {FAMILY}) WITH CHECK ({BYPASS} OR family_id = {FAMILY});'''
                 for t in FAMILY_TABLES)}
        {"".join(f'''
        CREATE POLICY system_only ON {t} FOR ALL TO app_backend USING ({BYPASS}) WITH CHECK ({BYPASS});'''
                 for t in ["processed_updates", "scheduler_state"])}
        CREATE POLICY read_version ON alembic_version FOR SELECT TO app_backend USING (true);
        CREATE POLICY audit_append ON audit_log FOR INSERT TO app_backend WITH CHECK (true);
        CREATE POLICY audit_read ON audit_log FOR SELECT TO app_backend USING ({BYPASS} OR family_id = {FAMILY});
      END IF;
    END $$;
    """)

    # Supabase: Data API (PostgREST) не должен видеть таблицы приложения вообще.
    op.execute("""
    DO $$
    DECLARE r text;
    BEGIN
      FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
          EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I', r);
          EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM %I', r);
          EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM %I', r);
          EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM %I', r);
          EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM %I', r);
          EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM %I', r);
        END IF;
      END LOOP;
    END $$;
    """)


def downgrade() -> None:
    for table in ALL_TABLES:
        op.execute(f"DROP POLICY IF EXISTS family_isolation ON {table}")
        op.execute(f"DROP POLICY IF EXISTS system_only ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS read_version ON alembic_version")
    op.execute("ALTER TABLE alembic_version DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS audit_append ON audit_log")
    op.execute("DROP POLICY IF EXISTS audit_read ON audit_log")
    # Роль app_backend не удаляется: у неё может быть пароль и активные подключения.
