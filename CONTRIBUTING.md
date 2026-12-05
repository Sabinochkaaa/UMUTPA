# Как вносить изменения

1. Ветка от `main`: `feature/<кратко>`, `fix/<кратко>`. В `main` напрямую не пушим.
2. Коммиты — [Conventional Commits](https://www.conventionalcommits.org/ru/): `feat(api): ...`, `fix(bot): ...`.
3. Перед PR (или `pre-commit install`):
   ```bash
   cd backend
   uv run ruff check .
   uv run mypy app scripts
   uv run pytest -q          # нужен PostgreSQL, см. backend/README.md
   ```
4. PR в `main`: зелёный CI, ревью владельца кода (CODEOWNERS).

## Правила бэкенда

- Слои: `api → services → repositories → db.models`. В роутах нет бизнес-логики, SQL только в репозитории.
- Любой метод с данными семьи принимает `family_id` и фильтрует по нему. Новый ресурс — тест IDOR.
- Новая таблица: колонка `family_id`, в миграции `ENABLE ROW LEVEL SECURITY` и политика
  (тест `test_every_table_has_rls` не пропустит иначе). Чувствительный текст — `EncryptedText`.
- Время — `timestamptz` (UTC), время задачи — `time` в поясе семьи.
- Изменение API: не ломать контракт `frontend/src/api/types.ts`; добавить запись в `docs/api-changes.md`
  и `CHANGELOG.md`, обновить `docs/openapi.json` (`uv run python -m scripts.export_openapi`).
- Миграции обратно совместимые: сначала добавить, в следующем релизе удалять.
- Секреты — только переменные окружения. В логи — идентификаторы, не данные.
