# Runbook: развёртывание и эксплуатация

Секреты задаются только в переменных Railway и GitHub Secrets. В этом документе, в git,
логах и PR их нет. `.env.example` — только имена.

## 1. Supabase (один раз на окружение)

1. Создать проект (регион ближе к пользователям, например Frankfurt). Пароль `postgres` — в менеджер паролей.
2. **Роль приложения.** Миграция `0002` создаёт `app_backend` без входа. Включить вход и задать пароль (SQL Editor):
   ```sql
   ALTER ROLE app_backend LOGIN PASSWORD '<сгенерировать 32+ символа>';
   ```
   Роль не обходит RLS и не может менять схему.
3. **Строки подключения** (Connect → Connection string, заменить только пароль):
   - `DATABASE_URL` — transaction pooler, порт **6543**, пользователь **`app_backend.<project-ref>`**,
     схема `postgresql+asyncpg://...`.
   - `DIRECT_DATABASE_URL` — session pooler, порт **5432**, пользователь `postgres.<project-ref>`.
     Нужен для миграций (`preDeployCommand`) и advisory lock планировщика. Прямое подключение
     `db.<ref>.supabase.co` работает только по IPv6 — Railway его не использует.
   - Если пользователь без `.<project-ref>`, пулер ответит `Tenant or user not found`.
4. **Storage:** создать бакет `media`, **Public: выключено**, лимит файла 10 MB,
   MIME: `image/jpeg, image/png, image/webp, image/heic, audio/*`.
5. **Data API:** миграция отзывает права `anon` и `authenticated`; дополнительно можно выключить
   Data API в настройках проекта — приложению он не нужен.
6. `SUPABASE_URL` и `SUPABASE_SERVICE_KEY` (service_role или secret key) — только в Railway.
   **Никогда во фронтенд и в репозиторий.**
7. TLS: по умолчанию `sslmode=require`. Для проверки сертификата скачать CA (Database Settings → SSL)
   в образ и задать `DB_SSL_ROOT_CERT`.

## 2. Telegram

1. @BotFather: `/newbot` → `TELEGRAM_BOT_TOKEN`, имя → `BOT_USERNAME`.
2. `/newapp` → URL `https://<домен>/app`, short name → `MINIAPP_SHORT_NAME`.
3. `TELEGRAM_WEBHOOK_SECRET`: 32+ символов из `A-Z a-z 0-9 _ -`
   (`python -c "import secrets;print(secrets.token_urlsafe(48))"`).
4. Webhook, команды и кнопка меню регистрируются сервером при старте (`TELEGRAM_SETUP_ON_START`,
   по умолчанию да в staging/production). Проверить: `getWebhookInfo` в @BotFather-клиенте или
   `curl https://api.telegram.org/bot<токен>/getWebhookInfo` с локальной машины.

## 3. Railway

Два окружения (Environments) одного проекта: `staging` и `production`, у каждого своя база Supabase
и свой бот.

1. New Project → Deploy from GitHub → `Sabinochkaaa/UMUTPA`. Railway больше не подключает `railway.json`
   к сервисам, которые раньше его не использовали (Config as Code устарел), поэтому настройки задаются
   в Settings сервиса, а `railway.json` остаётся справкой с теми же значениями:
   - Build → Builder: **Dockerfile**, Dockerfile Path: `/backend/Dockerfile`;
   - Deploy → Pre-deploy step: `alembic upgrade head`;
   - Deploy → Healthcheck Path: `/health/ready`;
   - Source → Wait for CI: включено (деплой только после зелёного GitHub Actions);
   - 1 реплика. Сборщик Railway не поддерживает `RUN --mount=type=secret`, в Dockerfile его нет.
2. Ветка: staging ← `main`, production ← тег/ручной деплой (Settings → Source).
3. Переменные (Variables), значения из менеджера паролей:

   | Переменная | staging | production |
   |---|---|---|
   | `ENV` | `staging` | `production` |
   | `DATABASE_URL`, `DIRECT_DATABASE_URL` | своя база | своя база |
   | `PUBLIC_BASE_URL` | `https://<staging-домен>` | `https://<домен>` |
   | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `BOT_USERNAME`, `MINIAPP_SHORT_NAME` | тестовый бот | боевой бот |
   | `JWT_SECRET` | своё | своё |
   | `FIELD_ENCRYPTION_KEYS` | своё | своё (`uv run python -m app.core.crypto`) |
   | `OPENAI_API_KEY` | ключ с лимитом | ключ с лимитом |
   | `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | свой проект | свой проект |
   | `SENTRY_DSN`, `METRICS_TOKEN` | по желанию | рекомендуется |
   | `DEMO_MISS_SECONDS`, `SEED_DEMO` | `20`, можно `true` | `SEED_DEMO` запрещён |
   | `DEMO_FAMILY` | `true` (по умолчанию) | `true` по умолчанию: демо-семья «Сәуле апа», код 7K2Q9M, создаётся один раз; `false` — не создавать |
   | `PORT` | `8080` (как Target port в Networking) | `8080` |

   Приложение **не стартует**, если в staging/production чего-то не хватает или секрет короче 32 символов.
4. Домен: Settings → Networking → Generate Domain или свой домен (CNAME). HTTPS выдаёт Railway.
5. Деплой: push в ветку → сборка → `alembic upgrade head` → новый контейнер → `/health/ready` → переключение
   трафика → старый контейнер получает SIGTERM и 25 секунд на завершение.

## 4. Мониторинг

Railway проверяет healthcheck только при деплое. Нужен внешний монитор (UptimeRobot, Better Stack —
бесплатных планов хватает), раз в минуту:

| URL | Ожидание | Что значит падение |
|---|---|---|
| `/health/live` | 200 | процесс мёртв |
| `/health/ready` | 200 | нет связи с базой |
| `/health/scheduler` | 200 | планировщик молчит > 3 минут: напоминания и оповещения не идут |

`/metrics` (Prometheus, `Authorization: Bearer $METRICS_TOKEN`): семьи, outbox по статусам
(`failed` растёт — проблема с Telegram), события за 24 часа, время последнего прогона планировщика.

Логи: JSON в stdout (Railway → Logs). У каждого запроса `request_id` (он же в заголовке
`X-Request-ID` и в теле ошибки) — по нему ищется запрос пользователя. Персональные данные,
токены и пути экрана пожилого в логи не пишутся.

## 5. Типовые ситуации

**Деплой упал на миграции.** Контейнер не переключается, работает старый. Смотреть логи
pre-deploy, исправить миграцию новым коммитом. Откат схемы: `uv run alembic downgrade -1` с
`DIRECT_DATABASE_URL` локально — только если миграция не удаляла данные.

**Откат версии.** Railway → Deployments → предыдущий → Redeploy. Если между версиями была
миграция, сначала убедиться, что старый код работает с новой схемой (миграции пишутся
обратно совместимыми: сначала добавить, потом удалять).

**`/health/scheduler` = 503.** Проверить логи `scheduler_*`. `scheduler_lock_lost` — пропала связь
с session pooler; процесс сам переподключится. Если два экземпляра — второй ждёт блокировку, это норма.

**Telegram не доставляет.** `/metrics` → `umutpa_notifications{status="failed"}`. Ошибки 403 —
пользователь заблокировал бота (не ретраится). Проверить webhook: `getWebhookInfo`, поле `last_error_message`.

**Модель недоступна.** Circuit breaker открывается после 3 ошибок на 60 секунд; фразы и ответы
идут по шаблонам, черновики из текста возвращают 503 «Агент недоступен». Оповещения о пропусках
от модели не зависят.

**Потерян телефон пожилого.** В кабинете: сменить ссылку (`POST /api/family/elder-link/rotate`).

## 6. Ротация секретов

| Секрет | Как |
|---|---|
| `JWT_SECRET` | новый → `JWT_SECRET`, старый → `JWT_SECRET_PREVIOUS`; через 24 часа убрать `JWT_SECRET_PREVIOUS` |
| `FIELD_ENCRYPTION_KEYS` | новый ключ **первым** через запятую, старые оставить: читаются все, пишется первым. Перешифровка старых строк — разовый скрипт; удалить старый ключ только после неё |
| `TELEGRAM_BOT_TOKEN` | @BotFather `/revoke` → новое значение → редеплой (webhook перерегистрируется) |
| `TELEGRAM_WEBHOOK_SECRET` | новое значение → редеплой |
| Пароль `app_backend` | `ALTER ROLE app_backend PASSWORD ...` → обновить `DATABASE_URL` → редеплой |
| `SUPABASE_SERVICE_KEY`, `OPENAI_API_KEY` | выпустить новый, обновить, редеплой, отозвать старый |

## 7. Бэкапы

Supabase Free — без автоматических бэкапов; Pro — ежедневные, 7 дней. Перед рискованной миграцией:
`pg_dump` через session pooler. Поля в дампе зашифрованы: без `FIELD_ENCRYPTION_KEYS` дамп не прочитать —
ключи хранить отдельно от дампов.
