# Umutpa backend

FastAPI + PostgreSQL (Supabase) + APScheduler + aiogram + OpenAI. Источник истины по API и данным — `docs/spec/TZ_v4.md`.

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
  bot/           aiogram: команды, кнопки, тексты
```

Подробности: `docs/architecture.md`, эксплуатация: `docs/runbook.md`.
