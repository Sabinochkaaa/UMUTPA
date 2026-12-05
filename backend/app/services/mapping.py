"""Перекладка строк БД в dataclass агентов (agents/types.py) — агенты не знают про SQLAlchemy."""

from __future__ import annotations

from app.agents import types as at
from app.db import models as m


def family(f: m.Family) -> at.Family:
    return at.Family(
        id=f.id, elder_name=f.elder_name, language=f.language, tz=f.tz, notes=f.notes or "",
        last_seen_at=f.last_seen_at, miss_minutes_urgent=f.miss_minutes_urgent,
        miss_minutes_normal=f.miss_minutes_normal, offline_minutes=f.offline_minutes,
        demo_mode=f.demo_mode, demo_miss_seconds=f.demo_miss_seconds, voice=f.voice or "",
    )


def relative(r: m.Relative) -> at.Relative:
    return at.Relative(id=r.id, name=r.name, relation=r.relation, telegram_id=r.telegram_id,
                       language=r.language, phone=r.phone, notify_order=r.notify_order,
                       email=r.email)


def task(t: m.Task) -> at.Task:
    return at.Task(
        id=t.id, type=t.type, title=t.title, time=t.time, repeat=dict(t.repeat or {"type": "daily"}),  # type: ignore[arg-type]
        hint=t.hint, urgent=t.urgent, active=t.active, phrase=t.phrase, audio_url=t.audio_key,
        repeat_phrase=t.repeat_phrase, repeat_audio_url=t.repeat_audio_key, photo_url=t.photo_key,
    )


def event(e: m.Event) -> at.Event:
    return at.Event(
        id=e.id, task_id=e.task_id, scheduled_at=e.scheduled_at, status=e.status,  # type: ignore[arg-type]
        confirmed_at=e.confirmed_at, confirmed_by=e.confirmed_by,  # type: ignore[arg-type]
        confirmed_by_name=e.confirmed_by_name, reminded_count=e.reminded_count,
        last_reminded_at=e.last_reminded_at, snooze_count=e.snooze_count,
        round_base=e.round_base or 0, snoozed_until=e.snoozed_until,
        notified=list(e.notified or []), notified_at=e.notified_at, claimed_by=e.claimed_by,
        phone_online=e.phone_online,
    )


def outage(o: m.PhoneOutage) -> at.PhoneOutage:
    return at.PhoneOutage(start=o.started_at, end=o.ended_at)
