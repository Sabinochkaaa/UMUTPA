"""Агент-собеседник на экране близкого: собрать факты семьи, спросить агента, озвучить, сохранить,
при тревоге — сообщить родным (не чаще раза в 30 минут)."""

from __future__ import annotations

import json
import random
from datetime import timedelta

from fastapi import UploadFile
from sqlalchemy import select

from app import schemas as s
from app.agents import companion, texts
from app.bot import texts as bt
from app.db import models as m
from app.services import mapping, notify, uploads
from app.services.context import FamilyCtx
from app.services.media import media_family_id
from app.services.schedule import day_bounds
from app.services.stt import transcribe
from app.services.tts import synthesize_to_media

DISTRESS_EVERY = timedelta(minutes=30)
STATUS = {"done": "done", "missed": "not done", "snoozed": "postponed", "pending": "not yet", "reminded": "not yet"}


def now_text(ctx: FamilyCtx, lang: str) -> str:
    local = ctx.now.astimezone(mapping.family(ctx.family).zone)
    part = texts.PART_OF_DAY[lang][texts.part_of_day(local)].lower()
    month = texts.MONTH[lang][local.month - 1]
    day = texts.WEEKDAY[lang][local.weekday()]
    return f"{day}, {local.day} {month} {local.year}, {texts.fmt_time(local)} ({part})"


async def facts(ctx: FamilyCtx) -> companion.Facts:
    f = ctx.family
    lang = texts.lang_or_default(f.language)
    zone = mapping.family(f).zone
    start, end = day_bounds(f, ctx.now)
    events = await ctx.repo.events_between(f.id, start, end)
    tasks = {t.id: t for t in await ctx.repo.tasks(f.id)}
    today = []
    for e in events:
        t = tasks.get(e.task_id)
        if t is None:
            continue
        row = {"time": texts.fmt_hhmm(e.scheduled_at.astimezone(zone)), "title": t.title, "type": t.type,
               "status": STATUS.get(e.status, e.status)}
        if e.status == "done" and e.confirmed_at:
            row["done_at"] = texts.fmt_hhmm(e.confirmed_at.astimezone(zone))
        today.append(row)
    people = [{"name": c.name, "relation": texts.relation_label(c.relation, lang) or c.relation,
               "about": c.phrase[:200]} for c in await ctx.repo.cards(f.id)]
    mems = [{"id": x.id, "album": x.album, "title": x.title, "year": x.year, "text": x.text[:300]}
            for x in (await ctx.repo.memories(f.id))[:40]]
    call = next((r for r in sorted(f.relatives, key=lambda r: (r.notify_order, r.id))), None)
    return companion.Facts(now=now_text(ctx, lang), today=today, people=people, memories=mems,
                           call=call.name if call else "", address=f.home_address or "")


def _history(raw: str | None) -> list[dict]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    return [{"who": str(x.get("who", ""))[:10], "text": str(x.get("text", ""))[:300]}
            for x in data[-6:] if isinstance(x, dict)]


async def _alert(ctx: FamilyCtx, said: str) -> None:
    f = ctx.family
    slot = int(ctx.now.timestamp() // DISTRESS_EVERY.total_seconds())
    quote = " ".join(said.split())[:200] or "…"
    for r in f.relatives:
        await notify.to_relative(ctx.repo, family_id=f.id, relative_id=r.id, telegram_id=r.telegram_id,
                                 email=r.email, key=f"distress:{f.id}:{slot}:{r.id}", kind="distress",
                                 text=bt.t(r.language, "distress", elder=f.elder_name, said=quote))


async def respond(ctx: FamilyCtx, *, mode: companion.Mode, audio: UploadFile | None, text: str | None,
                  history: str | None, memory_id: int | None) -> s.CompanionOut:
    f = ctx.family
    lang = texts.lang_or_default(f.language)
    heard: str | None = None
    if audio is not None:
        data = await audio.read(ctx.settings.max_upload_bytes + 1)
        found = uploads.validate(data, kind=uploads.Kind.audio, max_bytes=ctx.settings.max_upload_bytes)
        heard = await transcribe(data, f"question.{found.ext}", lang)
    said = (heard or text or "").strip()[:400]
    known = await facts(ctx)
    focus_row: m.Memory | None = None
    if mode == "talk":
        rows = await ctx.repo.memories(f.id)
        focus_row = next((x for x in rows if x.id == memory_id), None) if memory_id else None
        if focus_row is None and rows:
            focus_row = random.choice([x for x in rows if x.title or x.text] or rows)  # noqa: S311 — не криптография
    if mode == "ask" and not said:
        reply = companion.Reply(companion.SORRY[lang].format(name=f.elder_name, call=known.call or "—"),
                                False, "other", ai=False)
    else:
        focus = ({"id": focus_row.id, "album": focus_row.album, "title": focus_row.title, "year": focus_row.year,
                  "text": focus_row.text[:300]} if focus_row else None)
        reply = await companion.respond(mode, language=lang, elder_name=f.elder_name, said=said, facts=known,
                                        history=_history(history), focus=focus)
    ctx.session.add(m.ElderTalk(family_id=f.id, at=ctx.now, mode=mode, said=said, answer=reply.answer,
                                topic=reply.topic, known=reply.known, distress=reply.distress))
    if reply.distress:
        await _alert(ctx, said)
    token = media_family_id.set(f.id)
    try:
        key = await synthesize_to_media(reply.answer, lang, timeout=10, voice=f.voice)
    finally:
        media_family_id.reset(token)
    mem_id = reply.memory_id or (focus_row.id if focus_row else None)
    mem = await ctx.repo.memory(f.id, mem_id) if mem_id else None
    memory = (s.CompanionMemory(id=mem.id, title=mem.title or mem.album, year=mem.year,
                                photo_url=await ctx.views.url(mem.photo_key)) if mem else None)
    return s.CompanionOut(heard=heard, answer=reply.answer, audio_url=await ctx.views.url(key), known=reply.known,
                          topic=reply.topic, distress=reply.distress, lost=reply.lost, memory=memory)


async def recent(ctx: FamilyCtx, days: int = 7, limit: int | None = 200) -> list[s.TalkOut]:
    q = (select(m.ElderTalk).where(m.ElderTalk.family_id == ctx.family.id,
                                   m.ElderTalk.at >= ctx.now - timedelta(days=days))
         .order_by(m.ElderTalk.at.desc()).limit(limit))
    rows = (await ctx.session.execute(q)).scalars()
    return [s.TalkOut(at=x.at, mode=x.mode, said=x.said, answer=x.answer, topic=x.topic, known=x.known,
                      distress=x.distress) for x in rows]
