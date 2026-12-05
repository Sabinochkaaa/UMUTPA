# Изменения контракта API

Контракт — раздел «API: договорённость для троих» ТЗ v4 и `frontend/src/api/types.ts`.
Все пути, поля и форматы ответов из контракта сохранены. Ниже — только **добавления**
и уточнения поведения; фронтенду менять ничего не нужно. Полная схема — OpenAPI
(`/docs` и `/openapi.json` вне production).

## Уточнения поведения (без изменения формы ответов)

| Что | Было в ТЗ | Стало | Почему |
|---|---|---|---|
| Срок JWT | 7 дней | 24 часа (`JWT_TTL_SECONDS`) | Токен лежит в localStorage; короткий срок снижает ущерб от кражи. Mini App получает новый токен по initData при каждом открытии |
| Возраст initData | 24 часа | 1 час (`INITDATA_MAX_AGE_SECONDS`) | initData нужна только для обмена на JWT при открытии |
| Ошибки | `{"detail": "..."}` | `{"detail": "...", "error": {"code", "message", "request_id", ...}}` | `detail` сохранён — фронтенд читает его как раньше |
| 429 | — | `Retry-After` и `error.retry_after` | Лимиты на вход, создание семьи, агента, загрузки, poll |
| `photo_url`, `audio_url`, `elder_photo_url` | постоянные ссылки | подписанные ссылки Supabase Storage на 15 минут | Файлы в приватном бакете. Ссылку, полученную от сервера (например, из `/api/uploads/photo`), можно передавать обратно в `photo_url` — сервер извлекает ключ и проверяет, что файл этой семьи; чужая или внешняя ссылка → 400 `invalid_media` |
| `POST /api/drafts` с `image_data_url` | любой URL | только `data:image/(jpeg|png|webp);base64,...`, проверка по содержимому файла | Иначе модель скачивала бы произвольный адрес (SSRF) |
| `GET /api/schedule` | from/to | from/to обязательно с часовым поясом, период ≤ 62 дня | Иначе 400 `invalid_range` |
| Вход по коду семьи | — | от имени первого родственника в цепочке оповещений | В ТЗ вход по коду не привязан к человеку |
| `DELETE /api/tasks/{id}` | — | задача выключается (`active: false`), история сохраняется | Как в демо-API фронтенда |
| `POST /api/report/send` | — | 503 `no_recipients`, если в семье никто не привязал Telegram | Явная ошибка вместо тихого успеха |
| Экран пожилого: `/check` | `audio_url` | всегда `null`, текст озвучивает экран | Не плодим файлы на каждый вопрос |

## Новые поля во входных данных

- `POST /api/families`: `consent: boolean` (по умолчанию `true`; `false` → 422 `consent_required`). Время согласия сохраняется (GDPR).
- `PATCH /api/family`: `phone` — телефон текущего родственника (`me.phone`), для кнопки «Позвонить» на экране пожилого.
- `PATCH /api/family`: `voice` — голос озвучки семьи (id из `GET /api/voices`); в ответе `GET /api/family` новое поле `voice`.

## Новые эндпоинты

| Метод и путь | Зачем |
|---|---|
| `POST /api/family/elder-link/rotate` | Новая ссылка экрана пожилого, старая перестаёт работать сразу (потерян телефон) |
| `GET /api/family/export` | GDPR: выгрузка всех данных семьи в JSON |
| `DELETE /api/family` | GDPR: удаление семьи целиком (строки и файлы). Необратимо |
| `DELETE /api/family/me` | Родственник выходит из семьи (последний — 409, удаляйте семью) |
| `GET /health/live`, `/health/ready`, `/health/scheduler` | Railway и внешний мониторинг |
| `GET /metrics` | Prometheus; в staging/production только с `Authorization: Bearer $METRICS_TOKEN` |
| `GET /api/voices` | Четыре голоса озвучки на выбор семьи |


## Поликлиники, врачи, волонтёры (миграция 0013)

Существующие эндпоинты не менялись. Новое:

- Сотрудники, `Authorization: Bearer <токен сотрудника>` (audience `umutpa-staff`, токен родственника не подходит):
  `POST /api/pro/login`, `POST /api/pro/login/telegram`, `GET /api/pro/me`, `POST /api/pro/me/password`,
  `POST /api/pro/me/telegram`, `GET /api/pro/clinics/public`, `POST /api/pro/volunteers/signup`.
- Админ и поликлиника: `GET /api/pro/admin/stats` (админ), `GET|POST /api/pro/clinics`, `PATCH /api/pro/clinics/{id}`,
  `GET|POST /api/pro/staff`, `PATCH /api/pro/staff/{id}`, `POST /api/pro/staff/{id}/reset-password`,
  `POST /api/pro/staff/{id}/verify`, `POST /api/pro/certificates/{code}/revoke` (админ).
- Врач: `GET|POST /api/pro/patients`, `POST /api/pro/patients/attach`, `GET|DELETE /api/pro/patients/{id}`,
  `PUT /api/pro/patients/{id}/doctor`, `PUT /api/pro/patients/{id}/card`, `POST /api/pro/patients/{id}/prescriptions`,
  `PATCH /api/pro/prescriptions/{id}`, `POST /api/pro/patients/{id}/files`, `DELETE /api/pro/files/{id}`,
  `POST /api/pro/patients/{id}/appointments`, `PATCH /api/pro/appointments/{id}`, `GET /api/pro/agenda`.
- Волонтёр: `GET /api/pro/volunteer/requests`, `POST /api/pro/volunteer/requests/{id}/offer`,
  `GET /api/pro/volunteer/links`, `POST /api/pro/volunteer/links/{id}/visits`, `GET /api/pro/volunteer/progress`,
  `POST /api/pro/volunteer/certificates`.
- Родственник (токен кабинета): `GET /api/care`, `POST /api/care/prescriptions/{id}/bought`, `POST|DELETE /api/care/files`,
  `GET /api/volunteers`, `POST /api/volunteers/requests`, `PATCH /api/volunteers/requests/{id}`,
  `POST /api/volunteers/links/{id}` (`accept|decline|end`), `POST /api/volunteers/visits/{id}` (`confirm|reject`).
- Публично: `GET /api/certificates/{code}` — проверка сертификата (без данных семьи).
- Публично: `GET /api/volunteers/rating` — рейтинг проверенных волонтёров (топ-50): место, имя, район,
  поликлиника, подтверждённые дни, число семей и сертификатов, уровень `gold|silver|bronze|starter`
  (от 30/14/7 дней). Данных семей и пожилых нет.
- `GET /api/family/export` дополнительно содержит `care` и `volunteers`.
