# Umutpa backend

FastAPI + PostgreSQL (Supabase) + APScheduler + Telegram Bot API + OpenAI. Источник истины по API и данным — `docs/spec/TZ_v4.md`.

## Быстрый старт

```bash
cd backend
uv sync                         # Python 3.12, зависимости строго по uv.lock
cp ../.env.example ../.env      # локальные значения; .env не коммитится
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --workers 1
uv run pytest -q                # нужен PostgreSQL: TEST_DATABASE_URL (по умолчанию app:app@localhost/app_test)
```

Весь стек в Docker: `docker compose up --build` из корня репозитория.

## Слои

```
app/
  main.py        create_app(): middleware, обработчики ошибок, роутеры, раздача фронтенда
  core/          config (pydantic-settings), logging (structlog JSON), errors, middleware, sentry
  api/           роутеры: только разбор запроса и вызов сервиса, без бизнес-логики
  services/      бизнес-логика и внешние клиенты (OpenAI, Telegram, Storage)
  repositories/  доступ к БД (только параметризованные запросы ORM)
  db/            engine, сессия-на-запрос, модели
  agents/        ИИ-агенты (чистые функции, без БД)
  bot/           тексты бота (обработчик webhook — services/bot.py)
```

Подробности: [архитектура](../docs/architecture.md), [эксплуатация и деплой](../docs/runbook.md),
[безопасность](../docs/security.md), [персональные данные](../docs/privacy-and-data-flow.md),
[изменения API](../docs/api-changes.md), [OpenAPI](../docs/openapi.json).

## Тесты

Интеграционные тесты (`-m db`) применяют миграции к `TEST_DATABASE_URL` и подключаются
ролью `app_backend`, то есть через RLS. Роли базы нужен `CREATEROLE` (в CI — суперпользователь контейнера).

```bash
uv run pytest -q --cov=app            # всё, порог покрытия в CI — 80%
uv run pytest -q -m "not db"          # без базы
uv run python -m scripts.export_openapi   # обновить docs/openapi.json после изменения API
```

## Полезное

```bash
uv run python -m app.core.crypto       # ключ для FIELD_ENCRYPTION_KEYS
SEED_DEMO=1 uv run python -m scripts.seed_demo   # демо-семья, код 7K2Q9M (не в production)
```
