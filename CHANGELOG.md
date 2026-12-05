# Changelog

Формат — [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/), версии — SemVer.
Изменения контракта API подробно — в [docs/api-changes.md](docs/api-changes.md).

## [Unreleased]

### Added
- Бэкенд FastAPI: все эндпоинты контракта ТЗ v4, бот (webhook), планировщик, outbox оповещений.
- PostgreSQL (Supabase): модели, миграции Alembic, RLS на всех таблицах, роль `app_backend`.
- Шифрование чувствительных полей (Fernet), подписанные ссылки на файлы в приватном бакете.
- GDPR: согласие при создании семьи, выгрузка и удаление данных, журнал аудита.
- API: `POST /api/family/elder-link/rotate`, `GET /api/family/export`, `DELETE /api/family`,
  `DELETE /api/family/me`, `/health/*`, `/metrics`; поле `phone` в `PATCH /api/family`,
  поле `consent` в `POST /api/families`.

### Changed
- Срок JWT 24 часа вместо 7 дней, initData принимается не старше 1 часа.
- Ошибки: к `detail` добавлен объект `error` с кодом и `request_id`.
- Ссылки на файлы — подписанные, на 15 минут.

### Security
- Проверка initData по HMAC, вебхук по секретному заголовку, лимиты запросов, CSP и заголовки,
  проверка файлов по содержимому, защита от IDOR в двух слоях (фильтры и RLS).
