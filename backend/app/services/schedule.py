"""Расписание и «Сегодня»: слоты задач в поясе семьи + уже созданные события."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from app import schemas as s
from app.agents import schedule as sched
from app.db import models as m
from app.services import mapping
from app.services.context import FamilyCtx

MAX_RANGE = timedelta(days=62)


def day_bounds(f: m.Family, now: datetime) -> tuple[datetime, datetime]:
    zone = mapping.family(f).zone
    d = now.astimezone(zone).date()
    start = datetime.combine(d, time(0), tzinfo=zone)
    return start, datetime.combine(d + timedelta(days=1), time(0), tzinfo=zone)


def local_date(f: m.Family, dt: datetime) -> date:
    return dt.astimezone(mapping.family(f).zone).date()


async def items_between(ctx: FamilyCtx, start: datetime, end: datetime) -> list[s.ScheduleItemOut]:
    f = ctx.family
    tasks = await ctx.repo.tasks(f.id)
    by_id = {t.id: t for t in tasks}
    events = await ctx.repo.events_between(f.id, start, end)
    by_slot = {(e.task_id, e.scheduled_at): e for e in events}
    slots = sched.slots_between([mapping.task(t) for t in tasks if t.active], mapping.family(f), start, end)
    items: list[tuple[m.Task, datetime, m.Event | None]] = []
    for at_task, at in slots:
        items.append((by_id[at_task.id], at, by_slot.pop((at_task.id, at), None)))
    # События вне регулярного расписания: «Напомнить сейчас», задача уже выключена или время изменено.
    items += [(e.task, e.scheduled_at, e) for e in by_slot.values()]
    items.sort(key=lambda x: (x[1], x[0].id))
    rels = f.relatives
    return [s.ScheduleItemOut(task=await ctx.views.task(t), scheduled_at=at,
                              event=await ctx.views.event(e, rels) if e else None) for t, at, e in items]


async def week_stats(ctx: FamilyCtx) -> tuple[int, int, list[tuple[date, int, int]]]:
    f = ctx.family
    today = local_date(f, ctx.now)
    start, _ = day_bounds(f, ctx.now - timedelta(days=6))
    _, end = day_bounds(f, ctx.now)
    events = await ctx.repo.events_between(f.id, start, end)
    bars = []
    for i in range(7):
        d = today - timedelta(days=6 - i)
        de = [e for e in events if local_date(f, e.scheduled_at) == d]
        bars.append((d, sum(e.status == "done" for e in de), sum(e.status == "missed" for e in de)))
    return sum(1 for b in bars if b[2] == 0), sum(b[2] for b in bars), bars


async def today(ctx: FamilyCtx) -> s.TodayOut:
    f = ctx.family
    start, end = day_bounds(f, ctx.now)
    items = await items_between(ctx, start, end)
    recent = await ctx.repo.open_events(f.id, ctx.now - timedelta(hours=24))
    missed = [e for e in recent if e.status == "missed" and e.claimed_by is None]
    missed.sort(key=lambda e: e.scheduled_at, reverse=True)
    nxt = next((i for i in items if i.scheduled_at > ctx.now and (i.event is None or i.event.status == "pending")),
               None)
    clean, missed_week, _ = await week_stats(ctx)
    return s.TodayOut(items=items, missed=[await ctx.views.event(e, f.relatives) for e in missed[:1]], next=nxt,
                      days_without_misses=clean, missed_week=missed_week)


async def schedule(ctx: FamilyCtx, start: datetime, end: datetime) -> list[s.ScheduleItemOut]:
    from app.core.errors import AppError

    if start.tzinfo is None or end.tzinfo is None:
        raise AppError("Нужны даты с часовым поясом (ISO 8601)", code="invalid_range")
    if end <= start or end - start > MAX_RANGE:
        raise AppError("Неверный период", code="invalid_range")
    return await items_between(ctx, start, end)
