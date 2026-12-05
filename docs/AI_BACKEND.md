# ИИ для бэкенда v4 (FastAPI): как подключить агентов

Зона ИИ из ТЗ v4: `backend/app/agents/`, `backend/app/services/` (openai, tts, stt), тексты бота, словари `frontend/src/i18n/`. Агенты не трогают базу. Они принимают простые dataclass из `agents/types.py` и возвращают результат, а сервер читает и пишет таблицы. Ни один агент не вызывает другого.

```
backend/app/
  agents/types.py      Family, Relative, Task, Event, PhoneOutage — поля как в таблицах ТЗ
  agents/texts.py      шаблоны на 4 языках, ответы экрана пожилого, дата «Сенбі, 5 желтоқсан · Таң», родство
  agents/schedule.py   когда задача звучит: due_now, slots_between, next_occurrence, format_repeat
  agents/intake.py     приёмщик (модель)
  agents/reminder.py   напоминатель (модель + шаблон)
  agents/watchdog.py   дежурный (ТОЛЬКО правила)
  agents/reporter.py   отчётчик (модель + списки)
  services/openai_client.py  tts.py  stt.py
  bot/texts.py         все сообщения бота kk/ru (раздел 6)
  demo_data.py         демо-семья 7K2Q9M, задачи, карточки, события за неделю (раздел 10)
frontend/src/i18n/kk.json, ru.json   собираются: python -m scripts.build_i18n
```

## Запуск

```bash
cd backend
uv sync                                          # зависимости из uv.lock (requirements.txt больше нет)
uv run pytest -q tests/test_agents.py            # тесты агентов, без ключа и без сети
OPENAI_API_KEY=... uv run python -m scripts.ai_check   # сценарий демо на настоящих моделях
```

Переменные: `OPENAI_API_KEY`, `MEDIA_DIR` (по умолчанию `media`, раздаётся как `/media`), необязательные `OPENAI_TEXT_MODEL` (`gpt-6.1-terra`), `OPENAI_TTS_MODEL` (`gpt-4o-mini-tts`), `OPENAI_TTS_VOICE` (`marin`), `OPENAI_STT_MODEL` (`gpt-transcribe`). Без ключа всё работает на шаблонах и правилах, кроме разбора свободного текста (`AgentUnavailable`).

## Что добавить в таблицы

К полям из ТЗ агентам нужны:

| Таблица | Поле | Зачем |
| --- | --- | --- |
| `tasks` | `repeat_phrase`, `repeat_audio_url` | второй, короткий повтор («Сәуле апа, дәрі күтіп тұр») |
| `tasks` | `icon` (pill, doctor, walk, food, water, call, sleep, other) | 3D-иконка; приёмщик заполняет сам |
| `events` | `snooze_count`, `snoozed_until`, `last_reminded_at`, `notified_at`, `claimed_by`, `confirmed_by_name` | правила дежурного и «отложить дважды» |
| `families` | `phone_alerted` (bool), `offline_minutes` | «Телефон не на связи» один раз, потом «снова на связи» |
| `phone_outages` (start, end) | новая | для отчётчика: «45 минут без связи» |

## Эндпоинт → функция

| Эндпоинт | Что вызвать |
| --- | --- |
| `POST /api/drafts` (текст, фото) | `intake.intake(family, text=..., image_data_url=..., now=now, relative_lang=rel.language)`. Сохранить `draft.to_json()` в `drafts.parsed`. `AgentUnavailable` → 503 и `error.agent` |
| бот: любое сообщение | то же. Ответ: `intake.render_draft_message(draft, family, rel.language)` + кнопки `bot/texts`: `btn_confirm`, `btn_edit` (web_app `startapp=draft_<id>`), `btn_cancel`. Если `draft.question`, кнопки из `draft.options` + `btn_other_time` |
| бот: голосовое | `intake.intake_voice(family, ogg_bytes, "voice.ogg", now=now, relative_lang=...)` |
| бот: нажат вариант ответа | `intake.answer_question(family, draft, "21:00", now=now)` |
| `POST /api/drafts/{id}/confirm` | Для каждой `DraftTask` создать `tasks` (`title, hint, time, repeat, urgent, type, icon, phrase, repeat_phrase`), затем `reminder.prepare_task(family, task, keep_phrase=True)` и записать `audio_url`, `repeat_audio_url`. Ответ «Первое напоминание: сегодня, 15:00»: `schedule.first_reminder_text(tasks, family, now, lang)` |
| `POST /api/tasks`, `PATCH` (название, подсказка) | `reminder.prepare_task(family, task)` — новая фраза и аудио. Старые файлы: `services.tts.delete_media(url)` |
| `PATCH` с фразой от родственника | `reminder.prepare_task(family, task, keep_phrase=True)` |
| «Составить заново» | `reminder.prepare_task(family, task)` |
| планировщик, раз в минуту | `schedule.due_now(tasks, family, now)` → `INSERT … ON CONFLICT (task_id, scheduled_at) DO NOTHING`. Затем `watchdog.check(family, tasks, open_events, relatives, now, family.phone_alerted)` и выполнить действия (ниже). В демо-режиме запускать каждые 5–10 секунд |
| `GET /api/elder/{token}/poll` | Обновить `last_seen_at` (если был `phone_outages` без `end`, закрыть). Текущее событие: `watchdog.elder_open_event(events_today, now)`. Первый показ: `status=reminded`, `reminded_count=1`, аудио `audio_url`. После `RemindAgain`: `play: true` и `repeat_audio_url`. Дата сверху: `texts.date_line(local_now, family.language)` |
| `POST …/ack` | `status=done`, `confirmed_at=now`, `confirmed_by=button`. Если было `missed`: разослать `watchdog.late_done(...)` |
| `POST …/snooze` | Если `snooze_count < reminder.MAX_SNOOZES`: `snooze_count+1`, `status=snoozed`, `snoozed_until = now + reminder.snooze_delta(family)`. Иначе 409, кнопки «Позже» на экране нет |
| `POST /api/elder/{token}/voice` | `r = await reminder.handle_voice(family, audio, "answer.webm", event, task, tasks, events_today, now)`. Применить `r.action`: `done` (как ack, `confirmed_by=voice`), `snooze` (`snoozed_until=r.snooze_until`), `none`. Вернуть `heard, intent, screen, answer, answer_audio_url` |
| `GET /api/elder/{token}/check?type=med` | `reminder.med_check(family, tasks, events_today, now)` + озвучка `services.tts.synthesize_to_media(text, lang, timeout=8)` |
| карточка: «Предложить фразу» | `reminder.suggest_card_phrase(name, relation, about, family.language)` |
| карточка без голоса | `services.tts.synthesize_to_media(card.phrase, family.language)` |
| бот: голосовое с подписью имени | сохранить ogg как `audio_url` карточки, ответ `bot/texts`: `voice_saved` / `card_missing` |
| `GET /api/report?period=day\|week&lang=` | `rep = reporter.build_report(family, tasks, events_7d, relatives, period, now, outages, lang)`; `rep.summary = await reporter.summarize(family, rep, lang, now)`; вернуть `rep.to_json()`. `summary=None` → «Вывод появится, когда агент будет доступен» |
| бот `/today` | `reporter.render_today(family, tasks, events_today, lang, now, schedule.slots_between(tasks, family, start_of_day, end_of_day))` |
| вечерний отчёт 21:30 | `build_report(..., "day", ...)` + `summarize` + `reporter.render_evening(family, rep, lang, now)`, кнопка `btn_more` → `startapp=report_day`. Без модели блока 💬 нет |

## Действия дежурного

`watchdog.check` возвращает список, выполнить по порядку:

- `RemindAgain(event_id)` → `reminded_count += 1`, `last_reminded_at = now`, `status = reminded`. Следующий poll отдаёт `play: true` и `repeat_audio_url`.
- `MarkMissed(event_id)` → `status = missed`.
- `Notify(relative_id, telegram_id, text, kind, event_id, buttons)` → бот шлёт `text`. Кнопки `ill_call` / `already_done` / `snooze` — callback `ev:<id>:<kind>`, кнопка `open` — web_app (в личке) или URL `t.me/<bot>/<app>?startapp=<start_param>` (в группе).
- `SetNotified(event_id, relative_id)` → добавить в `events.notified`, `notified_at = now`.
- `SetPhoneAlert(alerted)` → `families.phone_alerted`; при `True` открыть запись `phone_outages`.

Нажатие кнопки под сообщением о пропуске: записать (`claimed_by` для «Я позвоню»; `status=done, confirmed_by=relative` для «Уже сделано»; `snoozed` на 15 минут для «Отложить»), затем всем получателям из `events.notified` дописать строку `watchdog.reaction_text(kind, actor, family, now, snooze_until, lang=recipient.language)`, чтобы второй родственник не звонил повторно.

Правила: обычная задача — один повтор на половине срока, срочная — два (на трети и двух третях). Пропуск: срочные через 15 минут, обычные через 30, в демо через `demo_miss_seconds` (20). Без реакции следующему в цепочке: через 10 / 15 минут, в демо через 30 секунд. «Не на связи» через `offline_minutes` (5), в демо через 60 секунд.

## Проверено на настоящих моделях (`scripts/ai_check.py`)

- «Маме утром в 9 таблетку от давления…, в среду в 15 врач» → две задачи: 09:00 каждый день, срочно, и терапевт в ближайшую среду в 15:00. Фразы на казахском, ответ на русском.
- Турецкий ввод → казахская фраза («Сәуле апа, көк қораптағы дәріні ішіңізші.»), ответ родственнику на турецком.
- «вечером ещё таблетка от сердца» → 19:00 помечено «не уверен», вопрос «Во сколько вечером напоминать?» с кнопками 18:00–21:00.
- Озвученные «Иә, іштім.» / «Кейінірек.» / «Мен дәрі іштім бе?» распознаны дословно → done / snooze / ответ по базе.
- Отчёт за неделю на демо-данных: «Вечерние таблетки пропущены три дня подряд, а позавчера телефон был не на связи 45 минут. Лекарство от давления принималось без пропусков всю неделю.» (и то же на казахском).

Прототип на Next.js (`app/`, `lib/`) остаётся рабочим демо той же логики, если бэкенд не успеет.
