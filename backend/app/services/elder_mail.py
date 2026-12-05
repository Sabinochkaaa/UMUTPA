"""Письма близкому (человеку с деменцией) на его почту — обычно Gmail на его телефоне.

1. Расписание в календарь: письмо со ссылками подписки (Google, iPhone) и файлом .ics.
   После подписки все дела стоят в календаре телефона и звенят в нужное время.
2. Напоминание в момент дела: та же фраза, что звучит на экране, и ссылка на экран.

Письма идут через outbox (notifications, channel=email, без relative_id): текст хранится
как «тема\\n\\nтело». Оповещения о пропусках по-прежнему получает только родня.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import quote

from app.core.config import Settings
from app.db import models as m
from app.repositories import Repo
from app.services import family as family_service
from app.services.mapping import family as family_map

KINDS = ("elder_calendar", "elder_reminder")
FRESH = timedelta(minutes=10)  # опоздавшее больше чем на 10 минут напоминание письмом не шлём


def _base(settings: Settings) -> str:
    return str(settings.public_base_url).rstrip("/")


def _kk(f: m.Family) -> bool:
    return f.language == "kk"


def calendar_text(settings: Settings, f: m.Family) -> str:
    ics = f"{_base(settings)}/api/calendar/{family_service.calendar_token(settings, f)}.ics"
    webcal = "webcal:" + ics.split(":", 1)[1]
    google = f"https://calendar.google.com/calendar/r?cid={quote(webcal, safe='')}"
    if _kk(f):
        return (f"{f.elder_name}, сіздің кестеңіз\n\n"
                f"Сәлеметсіз бе, {f.elder_name}!\n\nБарлық істеріңіз телефон күнтізбесінде тұрсын — "
                f"уақыты келгенде телефон өзі еске салады.\n\nGoogle Күнтізбе (Android): {google}\n"
                f"iPhone күнтізбесі: {webcal}\n\nҚосымшадағы umutpa.ics файлын ашсаңыз да болады.\n"
                f"Кесте өзгерсе, күнтізбе өзі жаңарады.\n\nUmutpa")
    return (f"Расписание: {f.elder_name}\n\n"
            f"Здравствуйте, {f.elder_name}!\n\nПусть все дела стоят в календаре телефона — "
            f"в нужное время телефон напомнит сам.\n\nGoogle Календарь (Android): {google}\n"
            f"Календарь iPhone: {webcal}\n\nМожно открыть и файл umutpa.ics во вложении.\n"
            f"Если расписание изменится, календарь обновится сам.\n\nUmutpa")


def reminder_text(settings: Settings, f: m.Family, e: m.Event) -> str:
    at = e.scheduled_at.astimezone(family_map(f).zone).strftime("%H:%M")
    phrase = e.task.phrase or e.task.title
    screen = f"{_base(settings)}/e/{family_service.elder_token_of(f)}"
    hint = f"\n{e.task.hint}" if e.task.hint else ""
    if _kk(f):
        return f"⏰ {at} · {e.task.title}\n\n{phrase}{hint}\n\nОрындағанда «Дайын» батырмасын басыңыз: {screen}"
    return f"⏰ {at} · {e.task.title}\n\n{phrase}{hint}\n\nКогда сделаете, нажмите «Готово»: {screen}"


async def enqueue_calendar(repo: Repo, settings: Settings, f: m.Family, now: datetime) -> bool:
    if not f.elder_email:
        return False
    return await repo.enqueue(family_id=f.id, dedupe_key=f"elder_cal:{f.id}:{int(now.timestamp())}", chat_id=None,
                              kind="elder_calendar", text=calendar_text(settings, f), channel="email")


async def enqueue_reminders(repo: Repo, settings: Settings, f: m.Family, events: list[m.Event],
                            now: datetime) -> int:
    """Письмо в момент дела: один раз на событие, только свежие (не старше 10 минут)."""
    if not f.elder_email:
        return 0
    sent = 0
    for e in events:
        if e.status in ("pending", "reminded") and e.scheduled_at <= now <= e.scheduled_at + FRESH:
            sent += await repo.enqueue(family_id=f.id, dedupe_key=f"elder:{e.id}", chat_id=None,
                                       kind="elder_reminder", text=reminder_text(settings, f, e),
                                       event_id=e.id, channel="email")
    return sent
