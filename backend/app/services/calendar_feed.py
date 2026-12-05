"""ICS-лента расписания семьи: подписка в Google, Apple или Outlook календаре.

Каждая активная задача — событие с повтором (RRULE) и напоминаниями (VALARM) за 10 минут, за 5 минут и в момент дела.
Ссылка секретная (HMAC от семьи и ссылки экрана пожилого): новая ссылка экрана меняет и её.
"""

from __future__ import annotations

from datetime import date, datetime

from app.db import models as m

DAYS = {1: "MO", 2: "TU", 3: "WE", 4: "TH", 5: "FR", 6: "SA", 7: "SU"}
ICON = {"med": "💊", "meeting": "🩺", "task": "✅"}


def _esc(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", r"\;").replace(",", "\\,")
            .replace("\r", "").replace("\n", "\\n"))


def _fold(line: str) -> str:
    """RFC 5545: строки длиннее 75 байт переносятся с пробелом в начале продолжения."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode()) > 74:
            out.append(cur)
            cur = " "
        cur += ch
    out.append(cur)
    return "\r\n".join(out)


def _start_date(t: m.Task, today: date) -> date | None:
    rep = t.repeat or {"type": "daily"}
    if rep.get("type") == "once":
        try:
            return date.fromisoformat(str(rep.get("date")))
        except ValueError:
            return None
    created = t.created_at.date() if t.created_at else today
    return min(created, today)


def build(f: m.Family, tasks: list[m.Task], now: datetime) -> str:
    today = now.date()
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Umutpa//Schedule//RU", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{_esc('Umutpa · ' + f.elder_name)}", f"X-WR-TIMEZONE:{f.tz}",
             "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for t in tasks:
        if not t.active:
            continue
        start = _start_date(t, today)
        if start is None:
            continue
        rep = t.repeat or {"type": "daily"}
        dt = datetime.combine(start, t.time).strftime("%Y%m%dT%H%M%S")
        title = f"{ICON.get(t.type, '')} {f.elder_name}: {t.title}".strip()
        lines += ["BEGIN:VEVENT", f"UID:task-{t.id}@umutpa", f"DTSTAMP:{stamp}",
                  f"DTSTART;TZID={f.tz}:{dt}", "DURATION:PT15M", f"SUMMARY:{_esc(title)}"]
        if t.hint:
            lines.append(f"DESCRIPTION:{_esc(t.hint)}")
        if rep.get("type") == "daily":
            lines.append("RRULE:FREQ=DAILY")
        elif rep.get("type") == "weekly":
            days = ",".join(DAYS[d] for d in sorted(rep.get("days") or []) if d in DAYS)
            lines.append(f"RRULE:FREQ=WEEKLY;BYDAY={days}" if days else "RRULE:FREQ=WEEKLY")
        # три напоминания в телефоне родных: за 10 минут, за 5 минут и в момент дела
        for trigger in ("-PT10M", "-PT5M", "PT0M"):
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(title)}", f"TRIGGER:{trigger}",
                      "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
