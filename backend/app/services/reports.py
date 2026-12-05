"""Отчёт за день/неделю (агент-отчётчик) и отправка в Telegram."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Literal

from app.agents import reporter
from app.db import models as m
from app.repositories import Repo
from app.services import mapping
from app.services.notify import miniapp_link, to_relative
from app.services.schedule import day_bounds
from app.services.telegram import Btn

Period = Literal["day", "week"]


async def build(repo: Repo, f: m.Family, period: Period, lang: str, now: Any,
                *, with_summary: bool = True) -> reporter.Report:
    start, end = day_bounds(f, now - timedelta(days=6))
    _, end = day_bounds(f, now)
    fam = mapping.family(f)
    events = await repo.events_between(f.id, start, end)
    tasks = await repo.tasks(f.id)
    outages = await repo.outages_since(f.id, start)
    report = reporter.build_report(fam, [mapping.task(t) for t in tasks], [mapping.event(e) for e in events],
                                   [mapping.relative(r) for r in f.relatives], period, now,
                                   [mapping.outage(o) for o in outages], lang=lang)
    if with_summary:
        report.summary = await reporter.summarize(fam, report, lang, now)
    return report


async def enqueue(repo: Repo, f: m.Family, period: Period, now: Any, settings: Any, *, key_suffix: str) -> int:
    """Сообщение с итогом каждому привязанному родственнику на его языке."""
    sent = 0
    for r in f.relatives:
        if r.telegram_id is None and not r.email:
            continue
        lang = "kk" if r.language == "kk" else "ru"
        report = await build(repo, f, period, lang, now)
        text = reporter.render_evening(mapping.family(f), report, lang, now)
        url = miniapp_link(settings, f"report_{period}")
        from app.bot import texts as bt

        buttons = [Btn(bt.t(lang, "btn_more"), url=url).as_json()] if url else []
        sent += await to_relative(repo, family_id=f.id, relative_id=r.id, telegram_id=r.telegram_id, email=r.email,
                                  key=f"report:{f.id}:{period}:{key_suffix}:{r.id}", kind="report", text=text,
                                  buttons=buttons)
    return sent
