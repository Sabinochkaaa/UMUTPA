"""Проверка ИИ на настоящих моделях по сценарию «Демо за 90 секунд».

cd backend && OPENAI_API_KEY=... ../.venv/bin/python -m scripts.ai_check
Аудио складывается в media/audio/ — его стоит послушать втроём.
"""

from __future__ import annotations

import asyncio
import time as clock
from datetime import datetime, timezone

from app import demo_data
from app.agents import intake, reminder, reporter
from app.agents.types import Event, Family
from app.services.openai_client import Models, ai_enabled
from app.services.tts import MEDIA_DIR, synthesize


def step(title: str) -> None:
    print(f"\n=== {title}")


async def main() -> None:
    assert ai_enabled(), "нужен OPENAI_API_KEY"
    print("text:", Models.text, "| tts:", Models.tts, Models.tts_voice, "| stt:", Models.stt)
    now = datetime.now(timezone.utc)
    fam = demo_data.family()
    ts = demo_data.tasks(now.astimezone(fam.zone).date())
    pill = ts[0]

    step("1. Приёмщик: «Маме утром в 9 таблетку от давления, в 15 врач»")
    t0 = clock.time()
    d = await intake.intake(fam, text="Маме утром в 9 таблетку от давления, белая коробка на кухне. В среду в 15 врач-терапевт",
                            now=now, relative_lang="ru")
    print(f"{clock.time() - t0:.1f}s")
    print(intake.render_draft_message(d, fam, "ru"))
    print("question:", d.question, d.options)

    step("1b. Турецкий ввод → казахская фраза")
    d2 = await intake.intake(fam, text="Anneme her akşam 21:00'de mavi kutudaki ilacı ver", now=now)
    for t in d2.tasks:
        print(t.title, t.time, t.repeat, "|", t.phrase, "| reply:", d2.reply, d2.reply_lang)

    step("1c. Неясное время → вопрос с вариантами")
    d3 = await intake.intake(fam, text="вечером ещё таблетка от сердца", now=now, relative_lang="ru")
    for t in d3.tasks:
        print(t.title_relative, t.time or "—", t.uncertain)
    print("question:", d3.question, d3.options)

    step("2. Напоминатель: фразы на 4 языках + аудио")
    for lang in ("kk", "ru", "tr", "en"):
        f = Family(elder_name="Сәуле апа" if lang in ("kk", "ru") else "Saule Teyze" if lang == "tr" else "Saule",
                   language=lang)
        p = await reminder.make_phrases(f, pill)
        print(f"{lang}: {p.phrase} | repeat: {p.repeat_phrase} | ai={p.ai}")
    prep = await reminder.prepare_task(fam, pill)
    print("audio:", prep.audio_url, prep.repeat_audio_url)

    step("2b. Голос: «Иә, іштім» / «кейін» / «іштім бе?»")
    event = Event(1, pill.id, now, status="reminded", reminded_count=1)
    for said in ("Иә, іштім.", "Кейінірек.", "Мен дәрі іштім бе?"):
        audio = await synthesize(said, "kk")
        r = await reminder.handle_voice(fam, audio or b"", "say.mp3", event, pill, ts, [], now, speak=False)
        print(f"said {said!r} → heard {r.heard!r} → {r.intent}/{r.action}: {r.answer}")

    step("3. «Я пила таблетку?» после отметки")
    done = Event(1, pill.id, now, status="done", confirmed_at=now)
    print(reminder.med_check(fam, ts, [done], now))

    step("5. Карточка «Кто это?» и отчёт за неделю")
    print(await reminder.suggest_card_phrase("Айгүл", "daughter", "Астанада тұрады", "kk"))
    events, outages = demo_data.week_events(now)
    rep = reporter.build_report(fam, ts, events, demo_data.relatives(), "week", now, outages, "ru")
    for lang in ("ru", "kk"):
        rep.summary = await reporter.summarize(fam, rep, lang, now)
        print(f"{lang}: {rep.summary}")
    print(reporter.render_evening(fam, rep, "ru", now))
    print("\nmedia:", MEDIA_DIR.resolve())


if __name__ == "__main__":
    asyncio.run(main())
