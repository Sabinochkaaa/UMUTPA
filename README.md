# Umutpa — помощник для людей с деменцией и их семей

Кейс 5 хакатона Tech QyzPU Niğde Hack. Родственник один раз рассказывает агенту, что и когда нужно делать пожилому человеку, а система сама напоминает голосом, проверяет выполнение и сообщает семье, если что-то пропущено.

Спецификация: [ТЗ v4](docs/spec/TZ_v4.md) и [Структура и контент](docs/spec/Structure_and_content.md).

![Лендинг, кабинет, отчёт, экран пожилого](docs/screens/2-today.png)

## Запуск сайта

### Самый простой способ: Docker (без Node.js)

1. Установите и запустите [Docker Desktop](https://www.docker.com/products/docker-desktop/).
2. Windows: дважды щёлкните `start-docker.bat`. Или в терминале:

```bash
docker compose up --build -d
```

3. Откройте http://localhost:5173, код семьи `7K2Q9M`. Остановить: `docker compose down`.

### Без Docker

Windows: дважды щёлкните `setup-windows.bat` — он поставит Node.js 22 (если нужно), зависимости и запустит сайт.

Нужен **Node.js 22 LTS** (минимум 22.12): https://nodejs.org. На Node 20.18 и старше Vite не запускается.

```bash
npm run setup     # один раз: зависимости фронтенда
npm run dev       # http://localhost:5173
```

Сейчас включён демо-режим без сервера (`frontend/.env`: `VITE_API_MOCK=1`):
- код семьи `7K2Q9M`;
- экран пожилого `/e/demo-elder-7K2Q9M-c2VjcmV0LXRva2Vu`.

Откройте кабинет и экран пожилого в двух вкладках. «Қазір еске салу» в кабинете — через несколько секунд напоминание на экране пожилого, через 20 секунд без ответа — пропуск.

## Структура

```
frontend/   Vue 3 + Vite + Tailwind v4: лендинг, кабинет (сайт и Telegram Mini App), экран пожилого
backend/    Python: четыре агента ИИ, озвучка, распознавание, тексты бота, демо-данные
            (FastAPI, база, планировщик и бот подключаются здесь же — см. docs/AI_BACKEND.md)
docs/       ТЗ, инструкции для команды, скриншоты
```

- [docs/FRONTEND.md](docs/FRONTEND.md) — фронтенд, демо-режим, эндпоинты сверх ТЗ.
- [docs/AI_BACKEND.md](docs/AI_BACKEND.md) — как серверу вызывать агентов, правила дежурного, проверки на настоящих моделях.

## ИИ

```bash
cd backend
python -m venv ../.venv && ../.venv/bin/pip install -r requirements.txt
../.venv/bin/pytest -q                                        # без ключа и сети
OPENAI_API_KEY=... ../.venv/bin/python -m scripts.ai_check    # на настоящих моделях
```

Ключ OpenAI хранится только на сервере, в `.env`, и никогда не попадает в репозиторий.

## Переменные окружения

Дважды щёлкните `setup-env.bat`: он создаст `backend/.env` и `frontend/.env`, спросит ключ OpenAI и токен бота, а `JWT_SECRET` и `TELEGRAM_WEBHOOK_SECRET` сгенерирует сам. Список всех переменных: `backend/.env.example`. Файлы `.env` в git не попадают — ключи передавайте только в личке.
