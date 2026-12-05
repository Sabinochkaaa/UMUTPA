# Архитектура

Один сервис FastAPI раздаёт API, принимает webhook Telegram, запускает планировщик и отдаёт
собранный фронтенд (Vue) с того же домена. База — Supabase PostgreSQL, файлы — Supabase Storage
(приватный бакет), модель — OpenAI. Развёртывание — Railway, один экземпляр.

## Компоненты

```mermaid
flowchart LR
    subgraph Clients
        MA[Mini App в Telegram<br/>кабинет родственника]
        WEB[Сайт<br/>вход по коду семьи]
        ELDER[Экран пожилого<br/>/e/&lt;токен&gt;]
        TG[Telegram]
    end

    subgraph Railway["Railway: один контейнер, uvicorn --workers 1"]
        API[FastAPI<br/>api → services → repositories]
        BOT[Обработчик webhook<br/>/tg/webhook]
        SCH[Планировщик<br/>APScheduler + advisory lock]
        OUT[Outbox<br/>отправка с ретраями]
        SPA[Статика фронтенда]
    end

    subgraph Supabase
        PGB[(Supavisor<br/>transaction pooler :6543)]
        PGS[(Supavisor<br/>session pooler :5432)]
        PG[(PostgreSQL<br/>RLS на всех таблицах)]
        ST[(Storage<br/>приватный бакет media)]
    end

    OAI[OpenAI<br/>текст, TTS, STT]

    MA -- JWT --> API
    WEB -- JWT --> API
    ELDER -- секрет в пути --> API
    TG -- секретный заголовок --> BOT
    API --> PGB
    BOT --> PGB
    SCH --> PGB
    SCH -. pg_try_advisory_lock .-> PGS
    PGB --> PG
    PGS --> PG
    API -- signed URL --> ST
    API -- circuit breaker --> OAI
    OUT -- Bot API --> TG
    SCH --> OUT
```

## Слои кода

```
backend/app/
  main.py          create_app(): middleware, ошибки, роутеры, lifespan (БД, Storage, бот, планировщик)
  core/            config (pydantic-settings), logging (structlog JSON + маскирование), errors,
                   middleware (request id), http_security (CSP, лимит тела), ratelimit, crypto, sentry
  api/             роуты: разбор запроса и вызов сервиса; context.py строит контекст и область RLS
  services/        бизнес-логика: family, tasks, drafts, schedule, events, elder, cards, reports,
                   scheduler, notify (outbox), bot; клиенты: telegram, storage, openai, tts, stt
  repositories/    доступ к БД; каждый метод данных семьи принимает family_id
  db/              engine, unit of work, модели, область RLS (set_config ... true = SET LOCAL)
  agents/          ИИ-агенты: чистые функции без БД (приёмщик, напоминатель, дежурный, отчётчик)
```

Правило зависимостей: `api → services → repositories → db.models`. Агенты не знают про БД:
`services/mapping.py` перекладывает строки в их dataclass.

## Запрос кабинета

```mermaid
sequenceDiagram
    participant C as Mini App
    participant M as Middleware
    participant D as cabinet_ctx
    participant S as Сервис
    participant R as Repo
    participant P as PostgreSQL

    C->>M: PATCH /api/events/42 (Bearer JWT)
    M->>M: request id, лимит тела, заголовки безопасности
    M->>D: проверка JWT (подпись, aud, iss, exp)
    D->>P: BEGIN; set_config('app.family_id', fam, true)
    D->>R: family(fam), relative(fam, sub)
    D->>S: FamilyCtx
    S->>R: event(fam, 42, lock=True)  -- SELECT ... FOR UPDATE
    R->>P: WHERE id=42 AND family_id=fam (+ RLS)
    S->>R: enqueue(...)  -- outbox в той же транзакции
    S-->>C: 200 TaskEvent
    D->>P: COMMIT
```

Чужой `id` даёт 404 дважды: фильтр `family_id` в репозитории и политика RLS в базе.

## Напоминание и пропуск

```mermaid
sequenceDiagram
    participant SCH as Планировщик (каждые 15 с)
    participant DB as PostgreSQL
    participant E as Экран пожилого
    participant O as Outbox
    participant T as Telegram

    SCH->>DB: INSERT event ON CONFLICT (task_id, scheduled_at) DO NOTHING
    E->>DB: poll: last_seen_at, pending → reminded, play=true
    SCH->>DB: повторы на 1/3 и 2/3 срока (play_pending)
    SCH->>DB: срок вышел: status=missed, notified=[первый]
    SCH->>O: notifications (dedupe_key missed:event:relative)
    O->>T: sendMessage с кнопками
    Note over SCH: нет реакции 10/15 минут → следующему в цепочке
    T->>DB: callback «Я позвоню» → claimed_by
    O->>T: editMessageText у всех получателей
```

## Ключевые решения

| Решение | Почему |
|---|---|
| Один процесс, `--workers 1`, `numReplicas: 1` | Планировщик внутри процесса; при деплое старый и новый контейнер живут одновременно — `pg_try_advisory_lock` оставляет лидером одного |
| Advisory lock через session pooler | Transaction pooler не держит сессионные блокировки; прямое подключение Supabase — только IPv6 |
| Prepared statements отключены | Требование transaction pooler (Supavisor) |
| Outbox для оповещений | Сбой Telegram не откатывает статус события и не теряет сообщение; `dedupe_key` исключает дубли |
| Обработка webhook после ответа 200 | Долгий вызов модели не вызывает повторной доставки; `update_id` отмечается до обработки |
| Шифрование полей в приложении | Телефоны, заметки, тексты в БД и бэкапах — только шифртекст |
| Токен экрана пожилого: хеш + шифртекст | Поиск по SHA-256, а кабинету по контракту нужно показать ссылку |
| Подписанные ссылки на 15 минут | Бакет приватный; ссылка из ответа сервера принимается обратно и проверяется на принадлежность семье |
| Агент-дежурный без модели | Оповещение семьи не зависит от внешнего сервиса |

## Ограничения

- Лимиты запросов — в памяти процесса. При одном экземпляре этого достаточно; для нескольких нужен Redis.
- Обработка webhook идёт фоновой задачей процесса: при падении контейнера в эту секунду обновление теряется (Telegram его уже не повторит).
- Голосовые ответы экрана сохраняются в бакет без автоочистки; фото, загруженное и не привязанное к задаче или карточке, тоже остаётся. Нужна периодическая чистка по префиксу.
