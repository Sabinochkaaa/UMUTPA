"""Сводка для врача и «Ранние признаки»: собрать 35 дней из БД и отдать агенту."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app import schemas as s
from app.agents import insights as agent
from app.db import models as m
from app.services import mapping
from app.services.context import FamilyCtx
from app.services.schedule import day_bounds

WINDOW = timedelta(days=35)


async def build(ctx: FamilyCtx, lang: str, *, with_brief: bool = True) -> s.InsightsOut:
    f, now = ctx.family, ctx.now
    start, _ = day_bounds(f, now - WINDOW)
    _, end = day_bounds(f, now)
    events = await ctx.repo.events_between(f.id, start, end)
    tasks = await ctx.repo.tasks(f.id)
    q = select(m.ElderTalk).where(m.ElderTalk.family_id == f.id, m.ElderTalk.at >= start)
    talks = [agent.Talk(at=x.at, said=x.said, topic=x.topic, known=x.known, distress=x.distress, mode=x.mode)
             for x in (await ctx.session.execute(q)).scalars()]
    # тревоги «вне дома» и «не знаю, где я»: по одной на момент, сколько бы родных ни получили
    q2 = select(m.Notification.dedupe_key, m.Notification.created_at).where(
        m.Notification.family_id == f.id, m.Notification.kind.in_(("geo_out", "lost")),
        m.Notification.created_at >= start)
    seen: dict[str, object] = {}
    for key, at in (await ctx.session.execute(q2)).all():
        seen.setdefault(key.rsplit(":", 1)[0], at)
    fam = mapping.family(f)
    ins = agent.build(fam, [mapping.task(t) for t in tasks], [mapping.event(e) for e in events], talks,
                      list(seen.values()), now, lang)  # type: ignore[arg-type]
    if with_brief:
        ins = await agent.brief(fam, ins, lang)
    return s.InsightsOut.model_validate(ins.to_json())
