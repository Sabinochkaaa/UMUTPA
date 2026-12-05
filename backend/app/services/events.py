"""Действия с событием: родственник («Сделано», «Я позвоню», «Отложить») и пожилой
(«Готово», «Позже», голос). Каждое действие — под блокировкой строки события, повтор
безопасен; о реакции узнают все, кому ушло сообщение о пропуске."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.agents import reminder
from app.agents import watchdog as wd
from app.core.errors import ConflictError, NotFoundError
from app.db import models as m
from app.repositories import Repo
from app.services import mapping, notify

RelativeAction = Literal["done", "snooze", "ill_call"]
REACTION_KIND: dict[str, Literal["ill_call", "already_done", "snooze"]] = {
    "done": "already_done", "ill_call": "ill_call", "snooze": "snooze"}


async def locked(repo: Repo, family_id: int, event_id: int) -> m.Event:
    e = await repo.event(family_id, event_id, lock=True)
    if e is None:
        raise NotFoundError("Событие не найдено")
    return e


def mark_done(e: m.Event, now: datetime, by: str, name: str | None = None) -> bool:
    """True — событие закрыто сейчас; False — уже было закрыто (повтор)."""
    if e.status == "done":
        return False
    e.status = "done"
    e.confirmed_at = now
    e.confirmed_by = by
    e.confirmed_by_name = name
    e.play_pending = False
    return True


async def relative_action(repo: Repo, f: m.Family, me: m.Relative, event_id: int, action: RelativeAction,
                          now: datetime) -> m.Event:
    e = await locked(repo, f.id, event_id)
    if e.status == "done" and action != "done":
        raise ConflictError("Уже отмечено как сделано", code="already_done")
    until: datetime | None = None
    if action == "done":
        if not mark_done(e, now, "relative", me.name):
            return e
        e.claimed_by = me.id
    elif action == "ill_call":
        if e.claimed_by == me.id:
            return e
        e.claimed_by = me.id
    else:
        until = now + reminder.snooze_delta(mapping.family(f))
        e.status = "snoozed"
        e.snoozed_until = until
        e.claimed_by = me.id
    await react(repo, f, me, e, action, now, until)
    await repo.audit(action=f"event.{action}", actor_type="relative", actor_id=me.id, family_id=f.id,
                     target_type="event", target_id=e.id)
    return e


async def react(repo: Repo, f: m.Family, me: m.Relative, e: m.Event, action: RelativeAction,
                now: datetime, until: datetime | None) -> None:
    fam, who = mapping.family(f), mapping.relative(me)
    for r in f.relatives:
        if (r.telegram_id is None and not r.email) or r.id not in (e.notified or []):
            continue
        line = wd.reaction_text(REACTION_KIND[action], who, fam, now, until, lang=r.language)
        await notify.to_relative(repo, family_id=f.id, relative_id=r.id, telegram_id=r.telegram_id, email=r.email,
                                 key=f"react:{e.id}:{action}:{me.id}:{r.id}:{int(now.timestamp())}",
                                 kind="reaction", text=line, event_id=e.id)


async def elder_done(repo: Repo, f: m.Family, e: m.Event, now: datetime, by: str) -> None:
    was_missed = e.status == "missed"
    if not mark_done(e, now, by):
        return
    if was_missed:  # сделано после пропуска: семья узнаёт
        for n in wd.late_done(mapping.family(f), mapping.task(e.task), mapping.event(e),
                              [mapping.relative(r) for r in f.relatives], now):
            await notify.to_relative(repo, family_id=f.id, relative_id=n.relative_id, telegram_id=n.telegram_id,
                                     email=n.email, key=f"late:{e.id}:{n.relative_id}", kind="late_done",
                                     text=n.text, event_id=e.id)
    await repo.audit(action="event.elder_done", actor_type="elder", family_id=f.id, target_type="event",
                     target_id=e.id, meta={"by": by})


def can_snooze(e: m.Event) -> bool:
    return e.snooze_count < reminder.MAX_SNOOZES and e.status in ("pending", "reminded")


async def elder_snooze(repo: Repo, f: m.Family, e: m.Event, now: datetime) -> datetime:
    if not can_snooze(e):
        raise ConflictError("Больше откладывать нельзя", code="no_more_snoozes")
    until = now + reminder.snooze_delta(mapping.family(f))
    e.status = "snoozed"
    e.snooze_count += 1
    e.snoozed_until = until
    e.play_pending = False
    await repo.audit(action="event.elder_snooze", actor_type="elder", family_id=f.id, target_type="event",
                     target_id=e.id)
    return until
