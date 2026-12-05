"""Когда задача должна звучать. Общая логика для планировщика, бота и экранов.

Повтор (jsonb): {"type": "daily"} · {"type": "weekly", "days": [1, 3, 5]} (1 = пн)
· {"type": "once", "date": "2026-12-09"}. Время задачи — в поясе семьи.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import texts
from .types import Family, Task


def occurs_on(task: Task, day: date) -> bool:
    if not task.active:
        return False
    r = task.repeat or {"type": "daily"}
    kind = r.get("type", "daily")
    if kind == "daily":
        return True
    if kind == "weekly":
        return day.isoweekday() in (r.get("days") or [])
    if kind == "once":
        return r.get("date") == day.isoformat()
    return False


def slot_utc(task: Task, day: date, tz: ZoneInfo) -> datetime:
    """scheduled_at события: дата + время задачи в поясе семьи → UTC."""
    return datetime.combine(day, task.time, tzinfo=tz).astimezone(timezone.utc)


def slots_between(tasks: list[Task], family: Family, start: datetime, end: datetime) -> list[tuple[Task, datetime]]:
    """Все (задача, scheduled_at) в интервале [start, end). Для «Расписание на неделю»."""
    tz = family.zone
    out = []
    day = start.astimezone(tz).date()
    last = end.astimezone(tz).date()
    while day <= last:
        for t in tasks:
            if occurs_on(t, day):
                at = slot_utc(t, day, tz)
                if start <= at < end:
                    out.append((t, at))
        day += timedelta(days=1)
    return sorted(out, key=lambda x: x[1])


def due_now(tasks: list[Task], family: Family, now: datetime,
            lookback: timedelta = timedelta(minutes=10)) -> list[tuple[Task, datetime]]:
    """Задачи, у которых время пришло за последние `lookback`.

    Планировщик раз в минуту вставляет события для них через
    INSERT … ON CONFLICT (task_id, scheduled_at) DO NOTHING — дубли не появятся.
    lookback покрывает пропущенные запуски (перезапуск сервера).
    """
    return slots_between(tasks, family, now - lookback, now + timedelta(seconds=1))


def next_occurrence(task: Task, family: Family, now: datetime, days: int = 8) -> datetime | None:
    found = slots_between([task], family, now, now + timedelta(days=days))
    return found[0][1] if found else None


def first_reminder_text(tasks: list[Task], family: Family, now: datetime, lang: str) -> str | None:
    """«Первое напоминание: сегодня, 15:00» / «Алғашқы еске салу: ертең, 09:00»."""
    times = [x for t in tasks if (x := next_occurrence(t, family, now))]
    if not times:
        return None
    at = min(times).astimezone(family.zone)
    today = now.astimezone(family.zone).date()
    kk = lang == "kk"
    if at.date() == today:
        when = "бүгін" if kk else "сегодня"
    elif at.date() == today + timedelta(days=1):
        when = "ертең" if kk else "завтра"
    else:
        when = f"{at.day} {texts.MONTH['kk' if kk else 'ru'][at.month - 1]}"
    label = "Алғашқы еске салу" if kk else "Первое напоминание"
    return f"{label}: {when}, {texts.fmt_hhmm(at)}"


def format_repeat(repeat: dict, lang: str) -> str:
    """Каждый день · По будням · Пн, Ср, Пт · Ср, 9 декабря (раздел 4.6)."""
    lang = lang if lang in ("kk", "ru") else "ru"
    r = repeat or {"type": "daily"}
    kind = r.get("type")
    if kind == "weekly":
        days = sorted(r.get("days") or [])
        if days == [1, 2, 3, 4, 5]:
            return "Жұмыс күндері" if lang == "kk" else "По будням"
        if days == [1, 2, 3, 4, 5, 6, 7]:
            kind = "daily"
        else:
            return ", ".join(texts.WEEKDAY_SHORT[lang][d - 1] for d in days)
    if kind == "once" and r.get("date"):
        d = date.fromisoformat(r["date"])
        return f"{texts.WEEKDAY_SHORT[lang][d.weekday()]}, {d.day} {texts.MONTH[lang][d.month - 1]}"
    return "Күн сайын" if lang == "kk" else "Каждый день"
