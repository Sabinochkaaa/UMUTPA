"""Задачи: CRUD, фраза и озвучка, «Напомнить сейчас», история за неделю."""

from __future__ import annotations

from datetime import time, timedelta

from app import schemas as s
from app.agents import reminder
from app.core.errors import NotFoundError
from app.db import models as m
from app.services import mapping
from app.services.context import FamilyCtx
from app.services.media import key_from_url, media_family_id
from app.services.schedule import day_bounds, local_date


def _time(v: str) -> time:
    h, mi = v.split(":")
    return time(int(h), int(mi))


async def get(ctx: FamilyCtx, task_id: int) -> m.Task:
    t = await ctx.repo.task(ctx.family.id, task_id)
    if t is None:
        raise NotFoundError("Задача не найдена")
    return t


async def voice(ctx: FamilyCtx, t: m.Task, *, keep_phrase: bool) -> None:
    """Фразы (агент или шаблон) и mp3 в Storage. Старые файлы удаляются."""
    token = media_family_id.set(ctx.family.id)
    try:
        prepared = await reminder.prepare_task(mapping.family(ctx.family), mapping.task(t), keep_phrase=keep_phrase)
    finally:
        media_family_id.reset(token)
    old = (t.audio_key, t.repeat_audio_key)
    t.phrase, t.repeat_phrase = prepared.phrase[:200], prepared.repeat_phrase[:200]
    t.audio_key, t.repeat_audio_key = prepared.audio_url, prepared.repeat_audio_url
    await ctx.media.delete(*old)


async def ensure_audio(ctx: FamilyCtx, t: m.Task) -> None:
    """Задача без mp3 (демо-данные, ключ модели появился позже): озвучить один раз, фразу не менять."""
    if t.audio_key is None and t.phrase:
        await voice(ctx, t, keep_phrase=True)


async def list_(ctx: FamilyCtx) -> list[s.TaskOut]:
    return [await ctx.views.task(t) for t in await ctx.repo.tasks(ctx.family.id)]


async def detail(ctx: FamilyCtx, task_id: int) -> s.TaskDetailOut:
    t = await get(ctx, task_id)
    f = ctx.family
    start, _ = day_bounds(f, ctx.now - timedelta(days=6))
    events = await ctx.repo.events_for_task_since(f.id, t.id, start)
    today = local_date(f, ctx.now)
    history = []
    for i in range(7):
        d = today - timedelta(days=6 - i)
        e = next((x for x in events if local_date(f, x.scheduled_at) == d), None)
        history.append(s.HistoryItem(date=d.isoformat(), status=e.status if e else None))  # type: ignore[arg-type]
    return s.TaskDetailOut(**(await ctx.views.task(t)).model_dump(), history=history)


async def create(ctx: FamilyCtx, body: s.TaskIn) -> s.TaskOut:
    f = ctx.family
    t = m.Task(family_id=f.id, type=body.type, icon=body.icon, title=body.title, hint=body.hint,
               photo_key=key_from_url(body.photo_url, f.id), time=_time(body.time), repeat=body.repeat.as_json(),
               urgent=body.urgent, active=body.active, phrase=body.phrase or "", repeat_phrase="")
    ctx.session.add(t)
    await ctx.session.flush()
    await voice(ctx, t, keep_phrase=bool(body.phrase))
    await ctx.repo.audit(action="task.create", actor_type="relative", actor_id=ctx.relative.id, family_id=f.id,
                         target_type="task", target_id=t.id)
    return await ctx.views.task(t)


async def patch(ctx: FamilyCtx, task_id: int, body: s.TaskPatchIn) -> s.TaskOut:
    t = await get(ctx, task_id)
    data = body.model_dump(exclude_unset=True)
    regenerate = data.pop("regenerate_phrase", False)
    if "photo_url" in data:
        new_key = key_from_url(data.pop("photo_url"), ctx.family.id)
        if new_key != t.photo_key:
            old, t.photo_key = t.photo_key, new_key
            await ctx.media.delete(old)
    if "time" in data and data["time"] is not None:
        t.time = _time(data.pop("time"))
    if "repeat" in data and body.repeat is not None:
        data.pop("repeat")
        t.repeat = body.repeat.as_json()
    phrase = data.pop("phrase", None)
    wording_changed = any(k in data and data[k] != getattr(t, k) for k in ("title", "hint"))
    for k, v in data.items():
        if v is not None:
            setattr(t, k, v)
    if phrase:
        t.phrase = phrase
        await voice(ctx, t, keep_phrase=True)
    elif regenerate or wording_changed:
        await voice(ctx, t, keep_phrase=False)
    await ctx.repo.audit(action="task.update", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="task", target_id=t.id,
                         meta={"fields": sorted(body.model_dump(exclude_unset=True))})
    return await ctx.views.task(t)


async def deactivate(ctx: FamilyCtx, task_id: int) -> None:
    """DELETE /api/tasks/{id}: задача выключается, история событий сохраняется (как в контракте)."""
    t = await get(ctx, task_id)
    t.active = False
    await ctx.repo.audit(action="task.deactivate", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="task", target_id=t.id)


async def remind_now(ctx: FamilyCtx, task_id: int) -> s.EventOut:
    t = await get(ctx, task_id)
    await ensure_audio(ctx, t)
    at = ctx.now.replace(microsecond=0)
    event_id = await ctx.repo.insert_event_if_absent(ctx.family.id, t.id, at)
    if event_id is None:  # двойной клик в ту же секунду: вернуть уже созданное
        events = await ctx.repo.events_between(ctx.family.id, at, at + timedelta(seconds=1))
        e = next(x for x in events if x.task_id == t.id)
    else:
        found = await ctx.repo.event(ctx.family.id, event_id)
        if found is None:
            raise NotFoundError()
        e = found
    await ctx.repo.audit(action="task.remind_now", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="event", target_id=e.id)
    return await ctx.views.event(e, ctx.family.relatives)
