"""Экран пожилого: poll раз в 10–15 секунд, «Готово», «Позже», голос, «Таблетка выпита?»,
карточки «Кто это?» и SOS. Доступ — по секретному токену ссылки (в БД — только хеш)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from fastapi import UploadFile

from app import schemas as s
from app.agents import reminder, texts
from app.agents import schedule as sched
from app.agents import watchdog as wd
from app.bot import texts as bt
from app.core.logging import get_logger
from app.db import models as m
from app.services import cards as cards_svc
from app.services import events as ev
from app.services import mapping, notify, uploads
from app.services import memories as memories_svc
from app.services import tasks as tasks_svc
from app.services.context import FamilyCtx
from app.services.media import media_family_id
from app.services.schedule import day_bounds
from app.services.tts import synthesize_to_media

POLL_LOOKBACK = timedelta(hours=3)
SOON_TTS_TIMEOUT = 6.0
# озвучка «через 10 минут: …»: фраза семьи повторяется каждый день — кэшируем ключ файла (по семье: файлы свои)
_soon_audio: dict[tuple[int, str, str | None], str] = {}

log = get_logger("elder")


def _hm(ctx: FamilyCtx, dt: object) -> str:
    return texts.fmt_time(dt.astimezone(mapping.family(ctx.family).zone))  # type: ignore[attr-defined]


async def _today(ctx: FamilyCtx) -> tuple[list[m.Task], list[m.Event]]:
    start, end = day_bounds(ctx.family, ctx.now)
    return await ctx.repo.tasks(ctx.family.id), await ctx.repo.events_between(ctx.family.id, start, end)


async def poll(ctx: FamilyCtx) -> s.ElderPollOut:
    f, now = ctx.family, ctx.now
    f.last_seen_at = now
    fam = mapping.family(f)
    open_rows = await ctx.repo.open_events(f.id, now - POLL_LOOKBACK, lock=True)
    chosen = wd.elder_open_event([mapping.event(e) for e in open_rows], now)
    event_out = None
    if chosen is not None:
        e = next(x for x in open_rows if x.id == chosen.id)
        play = False
        if e.status == "pending":
            e.status, e.reminded_count, e.last_reminded_at, play = "reminded", 1, now, True
        if e.play_pending:
            e.play_pending, play = False, True
        t = e.task
        if play:
            await tasks_svc.ensure_audio(ctx, t)
        is_repeat = e.reminded_count > 1
        photo, audio = await ctx.views.url(t.photo_key), await ctx.views.url(
            (t.repeat_audio_key or t.audio_key) if is_repeat else t.audio_key)
        event_out = s.ElderEventOut(
            id=e.id, task_id=t.id, type=t.type, icon=t.icon, title=t.title,  # type: ignore[arg-type]
            phrase=(t.repeat_phrase or t.phrase) if is_repeat else t.phrase, hint=t.hint, photo_url=photo,
            audio_url=audio, scheduled_at=e.scheduled_at, status=e.status, play=play,  # type: ignore[arg-type]
            repeat=is_repeat, can_snooze=ev.can_snooze(e))
    tasks, today_events = await _today(ctx)
    start, end = day_bounds(f, now)
    slots = sched.slots_between([mapping.task(t) for t in tasks if t.active], fam, start, end)
    have = {(e.task_id, e.scheduled_at) for e in today_events}
    by_id = {t.id: t for t in tasks}
    nxt = next(((t, at) for t, at in slots if at > now and (t.id, at) not in have), None)
    call = next((r for r in sorted(f.relatives, key=lambda r: (r.notify_order, r.id)) if r.phone), None)
    soon = await _soon(ctx, nxt[0].id, nxt[0].title, nxt[1]) if nxt else None
    return s.ElderPollOut(
        elder_name=f.elder_name, language=f.language, tz=f.tz, now=now, event=event_out,  # type: ignore[arg-type]
        next={"time": texts.fmt_hhmm(nxt[1].astimezone(fam.zone)), "title": nxt[0].title} if nxt else None,
        done_today=[{"title": by_id[e.task_id].title, "time": _hm(ctx, e.confirmed_at)}
                    for e in today_events if e.status == "done" and e.confirmed_at and e.task_id in by_id],
        snoozed=[{"title": by_id[e.task_id].title, "until": _hm(ctx, e.snoozed_until)}
                 for e in today_events if e.status == "snoozed" and e.snoozed_until and e.task_id in by_id],
        has_meds=any(t.type == "med" for t, _ in slots),
        call={"name": call.name, "phone": call.phone or ""} if call else None,
        geo=f.geo_enabled,
        outside=f.geo_enabled and f.geo_alerted,
        soon=soon,
    )


SCHEDULE_DAYS = 4
SCHEDULE_MAX = 40  # iOS держит до 64 уведомлений; по три на дело — с запасом


async def schedule(ctx: FamilyCtx) -> s.ElderScheduleOut:
    """Дела на ближайшие дни для нативного приложения: оно ставит уведомления за 10, за 5 минут и в срок
    прямо в телефоне — они сработают, даже если приложение закрыто."""
    f, now = ctx.family, ctx.now
    lang = texts.lang_or_default(f.language)
    tasks = [t for t in await ctx.repo.tasks(f.id) if t.active]
    by_id = {t.id: t for t in tasks}
    slots = sched.slots_between([mapping.task(t) for t in tasks], mapping.family(f), now,
                                now + timedelta(days=SCHEDULE_DAYS))
    out = []
    for t, at in slots[:SCHEDULE_MAX]:
        row = by_id[t.id]
        soon = {n: texts.SOON_TEMPLATE[lang].format(name=f.elder_name, lead=n, title=row.title)
                for n in texts.SOON_LEADS}
        out.append(s.ElderSlotOut(task_id=row.id, title=row.title, type=row.type, at=at, soon_10=soon[10],
                                  soon_5=soon[5], now=row.phrase or row.title))
    return s.ElderScheduleOut(elder_name=f.elder_name, language=f.language, tz=f.tz,  # type: ignore[arg-type]
                              slots=out)


async def _soon(ctx: FamilyCtx, task_id: int, title: str, at: datetime) -> s.ElderSoonOut | None:
    """Ближайшее дело через 10 минут или меньше: «через 10 минут», а с 5 минут — «через 5 минут»."""
    left = at - ctx.now
    if not timedelta(0) < left <= timedelta(minutes=texts.SOON_LEADS[0]):
        return None
    lead = next(n for n in reversed(texts.SOON_LEADS) if left <= timedelta(minutes=n))
    f = ctx.family
    lang = texts.lang_or_default(f.language)
    text = texts.SOON_TEMPLATE[lang].format(name=f.elder_name, lead=lead, title=title)
    key = _soon_audio.get((f.id, text, f.voice))
    if key is None:
        token = media_family_id.set(f.id)
        try:
            key = await synthesize_to_media(text, lang, timeout=SOON_TTS_TIMEOUT, voice=f.voice)
        finally:
            media_family_id.reset(token)
        if key:
            if len(_soon_audio) > 500:
                _soon_audio.clear()
            _soon_audio[(f.id, text, f.voice)] = key
    return s.ElderSoonOut(key=f"{task_id}:{at.isoformat()}:{lead}", task_id=task_id, title=title, at=at,
                          lead=lead, text=text, audio_url=await ctx.views.url(key))


async def ack(ctx: FamilyCtx, event_id: int) -> s.ElderAckOut:
    e = await ev.locked(ctx.repo, ctx.family.id, event_id)
    await ev.elder_done(ctx.repo, ctx.family, e, ctx.now, "button")
    return s.ElderAckOut(time=_hm(ctx, e.confirmed_at or ctx.now))


async def snooze(ctx: FamilyCtx, event_id: int) -> s.ElderSnoozeOut:
    e = await ev.locked(ctx.repo, ctx.family.id, event_id)
    until = await ev.elder_snooze(ctx.repo, ctx.family, e, ctx.now)
    return s.ElderSnoozeOut(until=until, minutes=max(1, round((until - ctx.now).total_seconds() / 60)))


async def voice(ctx: FamilyCtx, event_id: int | None, audio: UploadFile) -> s.ElderVoiceOut:
    data = await audio.read(ctx.settings.max_upload_bytes + 1)
    found = uploads.validate(data, kind=uploads.Kind.audio, max_bytes=ctx.settings.max_upload_bytes)
    f = ctx.family
    e = await ev.locked(ctx.repo, f.id, event_id) if event_id is not None else None
    tasks, today_events = await _today(ctx)
    token = media_family_id.set(f.id)
    try:
        result = await reminder.handle_voice(
            mapping.family(f), data, f"answer.{found.ext}", mapping.event(e) if e else None,
            mapping.task(e.task) if e else None, [mapping.task(t) for t in tasks],
            [mapping.event(x) for x in today_events], ctx.now)
    finally:
        media_family_id.reset(token)
    if e is not None and result.action == "done":
        await ev.elder_done(ctx.repo, f, e, ctx.now, "voice")
    elif e is not None and result.action == "snooze" and ev.can_snooze(e):
        await ev.elder_snooze(ctx.repo, f, e, ctx.now)
    return s.ElderVoiceOut(heard=result.heard, intent=result.intent, screen=result.screen, answer=result.answer,
                           answer_audio_url=await ctx.views.url(result.answer_audio_url))


async def check(ctx: FamilyCtx) -> s.ElderCheckOut:
    tasks, today_events = await _today(ctx)
    text = reminder.med_check(mapping.family(ctx.family), [mapping.task(t) for t in tasks],
                              [mapping.event(e) for e in today_events], ctx.now)
    token = media_family_id.set(ctx.family.id)
    try:  # казахского голоса в браузере обычно нет: озвучиваем сами, при сбое экран скажет текст сам
        key = await synthesize_to_media(text.replace("\n", ". "), ctx.family.language, timeout=8,
                                        voice=ctx.family.voice)
    finally:
        media_family_id.reset(token)
    return s.ElderCheckOut(text=text, audio_url=await ctx.views.url(key))


async def cards(ctx: FamilyCtx) -> list[s.CardOut]:
    rows = await ctx.repo.cards(ctx.family.id)
    await asyncio.gather(*(cards_svc.speak(ctx, c) for c in rows if c.audio_key is None))
    return [await ctx.views.card(c) for c in rows]


async def memories(ctx: FamilyCtx) -> list[s.MemoryOut]:
    rows = await ctx.repo.memories(ctx.family.id)
    # озвучка могла не получиться при сохранении (ИИ недоступен) — доделываем при открытии
    await asyncio.gather(*(memories_svc.speak(ctx, x) for x in rows if x.audio_key is None and memories_svc.spoken(x)))
    names = {r.id: r.name for r in await ctx.repo.relatives(ctx.family.id)}
    return [await ctx.views.memory(x, names.get(x.relative_id) if x.relative_id else None) for x in rows]


async def sos(ctx: FamilyCtx) -> s.SosOut:
    f = ctx.family
    when = texts.fmt_hhmm(ctx.now.astimezone(mapping.family(f).zone))
    minute = int(ctx.now.timestamp() // 60)
    sent = 0
    for r in f.relatives:
        sent += await notify.to_relative(ctx.repo, family_id=f.id, relative_id=r.id, telegram_id=r.telegram_id,
                                         email=r.email, key=f"sos:{f.id}:{minute}:{r.id}", kind="sos",
                                         text=bt.t(r.language, "sos", elder=f.elder_name, time=when))
    if f.chat_id is not None:
        lang = "kk" if f.language == "kk" else "ru"
        sent += await ctx.repo.enqueue(family_id=f.id, dedupe_key=f"sos:{f.id}:{minute}:chat", chat_id=f.chat_id,
                                       kind="sos", text=bt.t(lang, "sos", elder=f.elder_name, time=when))
    await ctx.repo.audit(action="elder.sos", actor_type="elder", family_id=f.id, meta={"recipients": sent})
    if not sent:
        log.warning("sos_without_recipients", family_id=f.id)
    # 0 — никому не ушло: экран не пишет «Семья уже знает», а предлагает позвонить самому
    return s.SosOut(notified=sent)
