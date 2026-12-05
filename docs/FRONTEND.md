# Фронтенд v4: Vue 3 + Vite + Tailwind v4

Одно SPA для лендинга, кабинета родственника (сайт и Telegram Mini App) и экрана пожилого. Дизайн-система «Тёплый фокус» из ТЗ v4: токены в `frontend/src/styles/app.css`.

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173, /api и /media проксируются на :8000
npm run build        # dist/ — его раздаёт FastAPI с того же домена
```

## Демо без сервера

`frontend/.env`: `VITE_API_MOCK=1` — запросы идут не на сервер, а в демо-сервер в браузере (`src/api/mock.ts`). Он отвечает по тому же контракту на демо-данных из раздела 10 и сам ведёт себя как дежурный:
- создаёт события в назначенное время;
- повторяет напоминание;
- через 20 секунд отмечает пропуск.

Данные лежат в localStorage. Кабинет и экран пожилого, открытые в двух вкладках одного браузера, видят одно и то же.

- Код семьи: `7K2Q9M`.
- Экран пожилого: `/e/demo-elder-7K2Q9M-c2VjcmV0LXRva2Vu`.
- Сбросить данные: `localStorage.removeItem('umutpa.mock.v1')`.

Когда сервер готов: `VITE_API_MOCK=0` (или удалить строку) и `VITE_BOT_USERNAME=<имя бота>`.

## Структура

```
src/
  api/types.ts        контракт API (snake_case, ISO-время)
  api/index.ts        все вызовы; MOCK переключает на mock.ts
  stores/session.ts   JWT + семья; вход по initData в Mini App
  composables/        useTelegram (MainButton, BackButton, тема, haptic, start_param),
                      useAudioUnlock (один <audio>, сигнал, Wake Lock), useRecorder,
                      usePolling, useFormat
  components/ui/      Button, Chip, StatusChip, Card, IconButton, Toggle, Sheet, TaskIcon…
  layouts/AppLayout   плавающее нижнее меню + «+», боковое меню от 1024 px
  pages/landing  pages/auth  pages/app  pages/elder
  i18n/kk.json ru.json  собираются: cd backend && python -m scripts.build_i18n
public/icons/         3D-иконки Fluent Emoji (MIT), WebP 3–8 КБ
public/demo/          заглушки фото — заменить фото участников команды
```

## Эндпоинты сверх таблицы ТЗ

Остальное — ровно по таблице «API: договорённость для троих».

| Метод и путь | Зачем |
| --- | --- |
| `POST /api/tts/preview` `{text}` → `{audio_url}` | «Тыңдау» у фразы в черновике до подтверждения |
| `POST /api/report/send?period=day` | «Отправить в семейный чат» |
| `POST /api/cards/suggest-phrase` `{name, relation, about}` → `{phrase}` | `reminder.suggest_card_phrase` |
| `POST /api/uploads/photo` (multipart `file`) → `{url}` | фото-подсказка задачи, фото карточки |
| `POST /api/elder/{token}/sos` | «Мне плохо» (P2) |

Тела запросов:

- `PATCH /api/events/{id}`: `{action: "done" | "snooze" | "ill_call"}`.
- `PATCH /api/drafts/{id}`: `{tasks}` (правка) или `{answer: "21:00"}` (ответ на вопрос агента).
- `POST /api/elder/{token}/voice`: multipart `audio` и `event_id`.
- Вход в Mini App: `POST /api/auth/telegram {init_data}` и `POST /api/auth/telegram/link {init_data, code, relation}`.

Формы ответов описаны в `src/api/types.ts`:

- `GET /api/today` возвращает `Today`.
- `GET /api/elder/{token}/poll` возвращает `ElderPoll`.
