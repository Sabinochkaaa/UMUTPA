"""Агент-отчётчик: списки сделанного и пропущенного + вывод словами.

`build_report` и `find_patterns` — без модели, всегда работают.
`summarize` — вывод модели (2–3 предложения). Без модели возвращает None:
на сайте «Вывод появится, когда агент будет доступен», в боте блок 💬 не уходит.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal

from ..bot import texts as bt
from ..services.openai_client import data_field, strict_object, structured, with_fallback
from . import texts
from . import watchdog as wd
from .types import Event, Family, PhoneOutage, Relative, Task

Period = Literal["day", "week"]

BY_LABEL = {
    "ru": {"button": "кнопкой", "voice": "голосом", "relative": "отметил родственник"},
    "kk": {"button": "батырмамен", "voice": "дауыспен", "relative": "туысы белгіледі"},
}


@dataclass
class DoneItem:
    task_id: int
    title: str
    scheduled: str          # "09:00"
    confirmed: str          # "9:05"
    by: str | None          # button / voice / relative
    by_name: str | None
    date: str
    late: bool = False      # сделано после «пропущено» (семью уже оповестили) или позже срока


@dataclass
class MissedItem:
    task_id: int
    title: str
    scheduled: str
    notified: list[str]     # имена
    date: str


@dataclass
class DayBar:
    date: str
    done: int
    missed: int


@dataclass
class Pattern:
    kind: Literal["missed_streak", "no_misses", "late", "offline"]
    task_id: int | None
    title: str | None
    count: int              # дней подряд / опозданий / минут без связи
    detail: str = ""        # для offline: "2026-12-03 19:10–19:55"


@dataclass
class Report:
    period: Period
    start: str
    end: str
    total: int
    done: list[DoneItem]
    missed: list[MissedItem]
    pending: int
    bars: list[DayBar]                 # 7 столбиков недели
    days_without_misses: int           # плитка «6 / 7»
    missed_week: int                   # плитка «2 · пропущено за неделю»
    late: int = 0                      # из сделанных — с опозданием
    patterns: list[Pattern] = field(default_factory=list)
    summary: str | None = None
    disclaimer: str = ""

    def to_json(self) -> dict:
        return asdict(self)


def _local_date(dt: datetime, family: Family) -> date:
    return dt.astimezone(family.zone).date()


def find_patterns(family: Family, tasks: dict[int, Task], events: list[Event], today: date,
                  outages: list[PhoneOutage], now: datetime) -> list[Pattern]:
    """Закономерности за 7 дней, заканчивая today."""
    week_start = today - timedelta(days=6)
    per_task: dict[int, dict[date, list[Event]]] = defaultdict(lambda: defaultdict(list))
    for e in events:
        d = _local_date(e.scheduled_at, family)
        if week_start <= d <= today:
            per_task[e.task_id][d].append(e)

    out: list[Pattern] = []
    for task_id, days in per_task.items():
        task = tasks.get(task_id)
        title = task.title if task else None
        # пропуски подряд, считая от последнего дня, где событие уже закончилось
        streak = 0
        for d in sorted(days, reverse=True):
            statuses = {e.status for e in days[d]}
            if statuses <= {"pending", "reminded", "snoozed"} and d == today:
                continue  # сегодняшнее ещё впереди
            if "missed" in statuses and "done" not in statuses:
                streak += 1
            else:
                break
        if streak >= 2:
            out.append(Pattern("missed_streak", task_id, title, streak))
        # вся неделя без пропусков (для задач, которые были все 7 дней)
        all_events = [e for evs in days.values() for e in evs]
        if len(days) >= 7 and all_events and all(e.status == "done" for e in all_events
                                                  if _local_date(e.scheduled_at, family) < today):
            out.append(Pattern("no_misses", task_id, title, len(days)))
        late = sum(1 for e in all_events if e.status == "done" and e.confirmed_at
                   and e.confirmed_at - e.scheduled_at > timedelta(minutes=30))
        if late >= 3:
            out.append(Pattern("late", task_id, title, late))

    for o in outages:
        end = o.end or now
        minutes = int((end - o.start).total_seconds() // 60)
        if minutes >= 15 and _local_date(o.start, family) >= week_start:
            s_loc, e_loc = o.start.astimezone(family.zone), end.astimezone(family.zone)
            out.append(Pattern("offline", None, None, minutes,
                               f"{s_loc.date().isoformat()} {texts.fmt_hhmm(s_loc)}–{texts.fmt_hhmm(e_loc)}"))
    order = {"missed_streak": 0, "offline": 1, "late": 2, "no_misses": 3}
    return sorted(out, key=lambda p: (order[p.kind], -p.count))


def build_report(family: Family, tasks: list[Task], events: list[Event], relatives: list[Relative],
                 period: Period, now: datetime, outages: list[PhoneOutage] | None = None,
                 lang: str = "ru") -> Report:
    """events: все события за последние 7 дней (для дня тоже: нужны плитки и закономерности)."""
    by_task = {t.id: t for t in tasks}
    names = {r.id: r.name for r in relatives}
    today = _local_date(now, family)
    start = today if period == "day" else today - timedelta(days=6)
    in_period = [e for e in events if start <= _local_date(e.scheduled_at, family) <= today
                 and e.scheduled_at <= now]
    in_period.sort(key=lambda e: e.scheduled_at)

    done, missed = [], []
    for e in in_period:
        title = by_task[e.task_id].title if e.task_id in by_task else "—"
        local = e.scheduled_at.astimezone(family.zone)
        if e.status == "done" and e.confirmed_at:
            task = by_task.get(e.task_id)
            # «Позже» самого близкого — не опоздание: срок считаем от отложенного времени
            due = (e.snoozed_until or e.scheduled_at) + (wd.miss_after(family, task) if task else timedelta(minutes=30))
            late = bool(e.notified) or e.confirmed_at > due
            done.append(DoneItem(e.task_id, title, texts.fmt_hhmm(local),
                                 texts.fmt_time(e.confirmed_at.astimezone(family.zone)),
                                 e.confirmed_by, e.confirmed_by_name, local.date().isoformat(), late))
        elif e.status == "missed":
            missed.append(MissedItem(e.task_id, title, texts.fmt_hhmm(local),
                                     [names[i] for i in e.notified if i in names], local.date().isoformat()))
    pending = len(in_period) - len(done) - len(missed)

    bars = []
    week_start = today - timedelta(days=6)
    for i in range(7):
        d = week_start + timedelta(days=i)
        day_events = [e for e in events if _local_date(e.scheduled_at, family) == d]
        bars.append(DayBar(d.isoformat(), sum(e.status == "done" for e in day_events),
                           sum(e.status == "missed" for e in day_events)))
    report = Report(
        period=period, start=start.isoformat(), end=today.isoformat(),
        total=len(in_period), done=done, missed=missed, pending=pending, bars=bars,
        days_without_misses=sum(1 for b in bars if b.missed == 0),
        missed_week=sum(b.missed for b in bars),
        late=sum(1 for d in done if d.late),
        patterns=find_patterns(family, by_task, events, today, outages or [], now),
        disclaimer=("Бұл бақылау ғана, медициналық кеңес емес." if lang == "kk"
                    else "Это наблюдение, а не медицинский совет."),
    )
    return report


# ---------------------------------------------------------------- вывод модели

SUMMARY_SYSTEM = """You write a short summary for the family of an elderly person with memory problems, based ONLY on the facts given.
Language: {lang_name}. 2-3 short sentences, plain words, calm tone.
Lead with what needs attention (missed several days in a row, phone offline), then what goes well.
You may gently suggest a practical step (call in advance, discuss the time of the dose with the doctor).
Never give medical advice, never mention doses, diagnoses or the word dementia. Do not invent numbers.
Refer to the elderly person as "{name}". Their gender is unknown: in Russian use impersonal or passive forms («вечерние таблетки пропущены», not «пропустила»). Write task titles naturally in {lang_name}, without quotes.
Kazakh example: «Кешкі дәрі үш күн қатарынан өткізіп алынды. Таңғы дәрі апта бойы үзіліссіз ішілді. Бұрнағы күні кешке телефон 45 минут байланыста болмады.» Use task titles as given (you may translate them into {lang_name}).
Example (Russian): «Вечерние таблетки пропущены три дня подряд. Утренний приём без пропусков всю неделю. Позавчера вечером телефон был не на связи 45 минут.»"""

SUMMARY_SCHEMA = strict_object({"summary": {"type": "string"}})

_cache: dict[str, str] = {}


def _facts(family: Family, report: Report, now: datetime) -> dict:
    today = _local_date(now, family)

    def rel_day(iso: str) -> str:
        delta = (today - date.fromisoformat(iso[:10])).days
        return {0: "today", 1: "yesterday", 2: "day before yesterday"}.get(delta, f"{delta} days ago")

    return {
        "period": report.period,
        "done": len(report.done), "total": report.total,
        "missed": [{"title": m.title, "time": m.scheduled, "day": rel_day(m.date)} for m in report.missed],
        "late_or_by_relative": [d.title for d in report.done if d.by == "relative"],
        "done_late": [f"{d.title} {d.scheduled}→{d.confirmed}" for d in report.done if d.late],
        "patterns": [
            {"kind": p.kind, "title": p.title, "count": p.count,
             **({"when": rel_day(p.detail), "time": p.detail[11:]} if p.kind == "offline" else {})}
            for p in report.patterns
        ],
    }


async def summarize(family: Family, report: Report, lang: str, now: datetime) -> str | None:
    lang = lang if lang in texts.LANGS else "ru"
    facts = _facts(family, report, now)
    key = hashlib.sha256(json.dumps([family.id, lang, facts], ensure_ascii=False, sort_keys=True)
                       .encode()).hexdigest()
    if key in _cache:
        return _cache[key]

    async def run() -> str:
        data = await structured(
            name="report_summary", schema=SUMMARY_SCHEMA,
            system=SUMMARY_SYSTEM.format(lang_name=texts.LANG_NAME[lang], name=data_field(family.elder_name, 60)),
            input=json.dumps(facts, ensure_ascii=False), timeout=25,
        )
        return data["summary"].strip()

    text, ai = await with_fallback("summary", run, lambda: "")
    if not ai or not text:
        return None
    if len(_cache) > 500:  # кеш на процесс: не растёт без границ
        _cache.clear()
    _cache[key] = text
    return text


# ---------------------------------------------------------------- сообщения бота

def render_evening(family: Family, report: Report, lang: str, now: datetime) -> str:
    """Вечерний отчёт в семейный чат (21:30). Кнопка «Подробнее»: startapp=report_day."""
    ui = "kk" if lang == "kk" else "ru"
    local = now.astimezone(family.zone)
    if report.period == "week":
        first = local - timedelta(days=6)
        head = bt.t(ui, "report_week_head", start=f"{first.day} {texts.MONTH[ui][first.month - 1]}",
                    end=f"{local.day} {texts.MONTH[ui][local.month - 1]}", elder=family.elder_name)
    else:
        head = bt.t(ui, "report_head", date=texts.date_line(local, ui, with_part=False).lower(),
                    elder=family.elder_name)
    done_line = bt.t(ui, "report_done", done=len(report.done), total=report.total)
    if report.late:
        done_line += " " + bt.t(ui, "report_late", n=report.late)
    lines = [head, "", done_line]
    if report.missed:
        items = ", ".join(f"{m.title} · {m.scheduled}" for m in report.missed)
        lines.append(bt.t(ui, "report_missed", items=items))
    else:
        lines.append(bt.t(ui, "report_none_missed"))
    if report.summary:
        lines += ["", f"💬 {report.summary}"]
    return "\n".join(lines)


def render_today(family: Family, tasks: list[Task], events_today: list[Event], lang: str,
                 now: datetime, slots: list[tuple[Task, datetime]]) -> str:
    """/today. slots — все задачи на сегодня (schedule.slots_between за день)."""
    ui = "kk" if lang == "kk" else "ru"
    local = now.astimezone(family.zone)
    lines = [bt.t(ui, "today_head", date=texts.date_line(local, ui, with_part=False).lower(),
                  elder=family.elder_name)]
    ev = {(e.task_id, e.scheduled_at): e for e in events_today}
    if not slots:
        lines.append(bt.t(ui, "today_empty"))
    for task, at in slots:
        e = ev.get((task.id, at))
        hhmm = texts.fmt_hhmm(at.astimezone(family.zone))
        if e and e.status == "done" and e.confirmed_at:
            lines.append(f"✅ {hhmm} {task.title} — {texts.fmt_time(e.confirmed_at.astimezone(family.zone))}")
        elif e and e.status == "missed":
            lines.append(f"❌ {hhmm} {task.title}")
        elif e and e.status == "snoozed":
            lines.append(f"⏰ {hhmm} {task.title}")
        else:
            lines.append(f"⏳ {hhmm} {task.title}")
    if family.last_seen_at is None:
        lines.append(bt.t(ui, "never"))
    else:
        from .watchdog import phone_online
        if phone_online(family, now):
            n = max(1, int((now - family.last_seen_at).total_seconds() // 60))
            lines.append(bt.t(ui, "online_ago", n=n))
        else:
            lines.append(bt.t(ui, "offline_since",
                              time=texts.fmt_hhmm(family.last_seen_at.astimezone(family.zone))))
    return "\n".join(lines)
