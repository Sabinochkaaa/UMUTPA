"""Сводка для врача и «Ранние признаки».

Все цифры считает код: приём каждой задачи за 30 дней, опоздания, как быстро близкий отвечает
на напоминание, сколько вопросов задаёт агенту-собеседнику и какие повторяет, выходы из дома,
ночная активность, тревога. «Ранние признаки» — сравнение последней недели с тремя предыдущими:
стало заметно хуже — признак с цифрами «было → стало».

Модель только пересказывает эти факты для врача и предлагает вопросы к нему. Диагнозов, доз
и прогнозов не пишет: это наблюдение семьи, а не медицинское заключение.
"""

from __future__ import annotations

import hashlib
import json
import re
import statistics
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta

from ..services.openai_client import data_field, strict_object, structured, with_fallback
from . import texts
from . import watchdog as wd
from .types import Event, Family, Task

DAYS = 30
RECENT = 7          # «сейчас» — последняя неделя
BEFORE = 21         # «было» — три недели до неё
NIGHT = (0, 5)      # 00:00–04:59


@dataclass
class Talk:
    at: datetime
    said: str
    topic: str = "other"
    known: bool = True
    distress: bool = False
    mode: str = "ask"


@dataclass
class TaskStat:
    title: str
    total: int
    done: int
    late: int
    missed: int
    rate: int           # % выполнено


@dataclass
class Week:
    start: str
    total: int
    done: int
    missed: int
    late: int
    delay_min: int | None   # медиана: через сколько минут близкий отмечает «Готово»
    questions: int
    distress: int
    outside: int


@dataclass
class Signal:
    kind: str           # missed_up, slower, questions_up, repeat_question, night, outside, distress, stable
    text: str           # готовая строка на языке семьи
    before: float | None = None
    now: float | None = None


@dataclass
class Insights:
    start: str
    end: str
    tasks: list[TaskStat]
    total: int
    done: int
    late: int
    missed: int
    by_relative: int
    weeks: list[Week]
    signals: list[Signal]
    frequent: list[dict]                 # {"text": вопрос, "count": n}
    summary: str = ""
    questions: list[str] = field(default_factory=list)
    disclaimer: str = ""
    ai: bool = False

    def to_json(self) -> dict:
        return asdict(self)


T = {
    "ru": {
        "missed_up": "Пропусков стало больше: {before}% → {now}% напоминаний за неделю.",
        "slower": "Отвечает на напоминания медленнее: обычно через {before} мин, на этой неделе через {now} мин.",
        "questions_up": "Вопросов стало больше: {before} → {now} в день.",
        "repeat_question": "Повторяет вопрос «{text}» — {now} раз за неделю.",
        "night": "Активность ночью (00:00–05:00): {now} ночей за неделю.",
        "outside": "Выходил(а) за домашнюю зону {now} раз за неделю (раньше в среднем {before}).",
        "distress": "Говорил(а) о тревоге или страхе {now} раз за неделю.",
        "stable": "За последнюю неделю заметных изменений нет.",
        "disclaimer": "Это наблюдения семьи и приложения, а не медицинское заключение. Выводы делает врач.",
        "q_missed": "Как сделать вечерний и пропускаемый приём проще: другое время, таблетница, напоминание от близких?",
        "q_slower": "Нормально ли, что реакция на напоминания стала медленнее? Нужен ли осмотр?",
        "q_questions": "Повторяющиеся вопросы участились — что это может значить и как отвечать дома?",
        "q_night": "Как наладить сон и что делать при ночной активности?",
        "q_outside": "Как обезопасить уходы из дома?",
        "q_distress": "Как помочь при тревоге и страхе, нужна ли коррекция лечения?",
        "q_default": "Есть ли что-то, за чем семье стоит следить внимательнее?",
    },
    "kk": {
        "missed_up": "Өткізіп алу көбейді: апталық еске салулардың {before}% → {now}%.",
        "slower": "Еске салуға баяу жауап береді: әдетте {before} мин, осы аптада {now} мин.",
        "questions_up": "Сұрақтар көбейді: күніне {before} → {now}.",
        "repeat_question": "«{text}» сұрағын қайталайды — аптасына {now} рет.",
        "night": "Түнгі белсенділік (00:00–05:00): аптасына {now} түн.",
        "outside": "Аптасына {now} рет үй аймағынан шықты (бұрын орта есеппен {before}).",
        "distress": "Аптасына {now} рет мазасыздық не қорқыныш туралы айтты.",
        "stable": "Соңғы аптада байқалатын өзгеріс жоқ.",
        "disclaimer": "Бұл отбасы мен қосымшаның бақылауы, медициналық қорытынды емес. Қорытындыны дәрігер жасайды.",
        "q_missed": "Өткізілетін дәріні қалай жеңілдетуге болады: басқа уақыт, дәрі қорабы, туыстардың қоңырауы?",
        "q_slower": "Еске салуға баяу жауап беруі қалыпты ма? Тексеру керек пе?",
        "q_questions": "Қайталанатын сұрақтар жиіледі — бұл нені білдіруі мүмкін және үйде қалай жауап берген дұрыс?",
        "q_night": "Ұйқыны қалай реттеуге болады, түнде оянса не істеу керек?",
        "q_outside": "Үйден кетіп қалудан қалай сақтанамыз?",
        "q_distress": "Мазасыздық пен қорқыныш кезінде қалай көмектесуге болады, емді түзету керек пе?",
        "q_default": "Отбасы неге көбірек көңіл бөлуі керек?",
    },
}


def _lang(lang: str) -> str:
    return "kk" if lang == "kk" else "ru"


def norm_question(s: str) -> str:
    s = re.sub(r"[^\w\s]", " ", s.lower().replace("ё", "е"))
    return " ".join(s.split())


def _local(dt: datetime, family: Family) -> datetime:
    return dt.astimezone(family.zone)


def _is_late(e: Event, task: Task | None, family: Family) -> bool:
    if not e.confirmed_at:
        return False
    due = (e.snoozed_until or e.scheduled_at) + (wd.miss_after(family, task) if task else timedelta(minutes=30))
    return bool(e.notified) or e.confirmed_at > due


def _pct(a: int, b: int) -> int:
    return round(100 * a / b) if b else 0


def build(family: Family, tasks: list[Task], events: list[Event], talks: list[Talk], outside: list[datetime],
          now: datetime, lang: str = "ru") -> Insights:
    """events: за последние 35 дней; outside: моменты тревог «вне дома» и «не знаю, где я»."""
    lang = _lang(lang)
    tt = T[lang]
    by_task = {t.id: t for t in tasks}
    today = _local(now, family).date()
    start = today - timedelta(days=DAYS - 1)
    past = [e for e in events if e.scheduled_at <= now and start <= _local(e.scheduled_at, family).date() <= today]

    stats: dict[int, list[int]] = {}
    for e in past:
        st = stats.setdefault(e.task_id, [0, 0, 0, 0])  # total, done, late, missed
        st[0] += 1
        if e.status == "done":
            st[1] += 1
            st[2] += _is_late(e, by_task.get(e.task_id), family)
        elif e.status == "missed":
            st[3] += 1
    task_stats = sorted((TaskStat(by_task[i].title if i in by_task else "—", total=v[0], done=v[1], late=v[2],
                                  missed=v[3], rate=_pct(v[1], v[0]))
                         for i, v in stats.items()), key=lambda x: (x.rate, -x.total))

    def in_days(dt: datetime, a: date, b: date) -> bool:
        return a <= _local(dt, family).date() <= b

    def window(a: date, b: date) -> dict:
        evs = [e for e in past if in_days(e.scheduled_at, a, b)]
        done = [e for e in evs if e.status == "done"]
        delays = [max(0, round((e.confirmed_at - (e.snoozed_until or e.scheduled_at)).total_seconds() / 60))
                  for e in done if e.confirmed_at and e.confirmed_by in ("voice", "button")]
        qs = [x for x in talks if x.mode == "ask" and in_days(x.at, a, b)]
        return {
            "total": len(evs), "done": len(done), "missed": sum(e.status == "missed" for e in evs),
            "late": sum(_is_late(e, by_task.get(e.task_id), family) for e in done),
            "delay": round(statistics.median(delays)) if delays else None,
            "questions": len(qs), "days": (b - a).days + 1,
            "distress": sum(x.distress for x in talks if in_days(x.at, a, b)),
            "outside": sum(1 for t in outside if in_days(t, a, b)),
            "nights": len({_local(x, family).date() for x in
                           [t.at for t in talks if in_days(t.at, a, b)]
                           + [e.confirmed_at for e in done if e.confirmed_at and e.confirmed_by != "relative"]
                           if in_days(x, a, b) and NIGHT[0] <= _local(x, family).hour < NIGHT[1]}),
        }

    weeks = []
    for i in range(3, -1, -1):
        b = today - timedelta(days=7 * i)
        a = b - timedelta(days=6)
        w = window(a, b)
        weeks.append(Week(a.isoformat(), w["total"], w["done"], w["missed"], w["late"], w["delay"], w["questions"],
                          w["distress"], w["outside"]))

    recent = window(today - timedelta(days=RECENT - 1), today)
    before = window(today - timedelta(days=RECENT + BEFORE - 1), today - timedelta(days=RECENT))
    signals: list[Signal] = []
    r_rate, b_rate = _pct(recent["missed"], recent["total"]), _pct(before["missed"], before["total"])
    if recent["missed"] >= 2 and r_rate - b_rate >= 15:
        signals.append(Signal("missed_up", tt["missed_up"].format(before=b_rate, now=r_rate), b_rate, r_rate))
    if recent["delay"] is not None and before["delay"] is not None and recent["delay"] >= 10 \
            and recent["delay"] >= 1.5 * max(before["delay"], 1):
        signals.append(Signal("slower", tt["slower"].format(before=before["delay"], now=recent["delay"]),
                              before["delay"], recent["delay"]))
    q_now = round(recent["questions"] / recent["days"], 1)
    q_before = round(before["questions"] / before["days"], 1)
    if q_now >= 3 and q_now >= 2 * q_before:
        signals.append(Signal("questions_up", tt["questions_up"].format(before=q_before, now=q_now), q_before, q_now))
    week_qs = [x.said for x in talks if x.mode == "ask" and x.said and in_days(x.at, today - timedelta(days=6), today)]
    counts = Counter(norm_question(q) for q in week_qs)
    sample = {norm_question(q): q for q in week_qs}
    for q, n in counts.most_common(2):
        if n >= 3:
            text = data_field(sample[q], 80)
            signals.append(Signal("repeat_question", tt["repeat_question"].format(text=text, now=n), None, n))
    if recent["nights"] >= 2:
        signals.append(Signal("night", tt["night"].format(now=recent["nights"]), None, recent["nights"]))
    out_before = round(before["outside"] / 3, 1)
    if recent["outside"] >= 2 and recent["outside"] > out_before:
        signals.append(Signal("outside", tt["outside"].format(now=recent["outside"], before=out_before),
                              out_before, recent["outside"]))
    if recent["distress"] >= 2:
        signals.append(Signal("distress", tt["distress"].format(now=recent["distress"]), None, recent["distress"]))
    if not signals:
        signals.append(Signal("stable", tt["stable"]))

    month_qs = [x.said for x in talks if x.mode == "ask" and x.said and in_days(x.at, start, today)]
    month_counts = Counter(norm_question(q) for q in month_qs)
    month_sample = {norm_question(q): q for q in month_qs}
    frequent = [{"text": month_sample[q], "count": n} for q, n in month_counts.most_common(5) if n >= 2]

    done = sum(s.done for s in task_stats)
    return Insights(
        start=start.isoformat(), end=today.isoformat(), tasks=task_stats, total=sum(s.total for s in task_stats),
        done=done, late=sum(s.late for s in task_stats), missed=sum(s.missed for s in task_stats),
        by_relative=sum(1 for e in past if e.status == "done" and e.confirmed_by == "relative"),
        weeks=weeks, signals=signals, frequent=frequent, questions=fallback_questions(signals, lang),
        disclaimer=tt["disclaimer"],
    )


def fallback_questions(signals: list[Signal], lang: str) -> list[str]:
    tt = T[_lang(lang)]
    key = {"missed_up": "q_missed", "slower": "q_slower", "questions_up": "q_questions",
           "repeat_question": "q_questions", "night": "q_night", "outside": "q_outside", "distress": "q_distress"}
    qs = list(dict.fromkeys(tt[key[s.kind]] for s in signals if s.kind in key))
    return (qs or [tt["q_default"]])[:5]


# ---------------------------------------------------------------- пересказ для врача

BRIEF_SYSTEM = """You prepare a one-page brief that a family brings to the doctor of an elderly person with
memory problems. Language: {lang_name}. Use ONLY the facts given (JSON): medicine and task adherence for 30 days,
weekly trends and signals of change. Write:
- summary: 3-4 short, neutral sentences for a doctor: what is taken reliably, what is missed or late, what changed
  in the last week compared with the previous three. Use the numbers from the facts, do not invent any.
- questions: 3-5 short practical questions the family can ask the doctor, based on the signals.
Never diagnose, never name diseases or stages, never suggest doses, drugs or stopping medicine, no prognosis.
Refer to the person as "{name}"; gender unknown — in Russian use impersonal forms."""

BRIEF_SCHEMA = strict_object({"summary": {"type": "string"},
                              "questions": {"type": "array", "items": {"type": "string"}}})
_cache: dict[str, tuple[str, list[str]]] = {}


async def brief(family: Family, ins: Insights, lang: str) -> Insights:
    lang = _lang(lang)
    facts = {
        "period_days": DAYS,
        "tasks": [{"title": t.title, "done": t.done, "total": t.total, "late": t.late, "missed": t.missed}
                  for t in ins.tasks],
        "weeks": [asdict(w) for w in ins.weeks],
        "signals": [s.text for s in ins.signals],
        "frequent_questions": ins.frequent,
    }
    key = hashlib.sha256(json.dumps([family.id, lang, facts], ensure_ascii=False, sort_keys=True)
                       .encode()).hexdigest()
    if key in _cache:
        ins.summary, ins.questions = _cache[key]
        ins.ai = True
        return ins

    async def run() -> tuple[str, list[str]]:
        data = await structured(
            name="doctor_brief", schema=BRIEF_SCHEMA,
            system=BRIEF_SYSTEM.format(lang_name=texts.LANG_NAME[lang], name=data_field(family.elder_name, 60)),
            input=json.dumps(facts, ensure_ascii=False), timeout=30)
        qs = [" ".join(q.split())[:200] for q in data["questions"] if q.strip()][:5]
        return " ".join(data["summary"].split())[:1200], qs

    result, ai = await with_fallback("doctor_brief", run, lambda: ("", []))
    if ai and result[0]:
        if len(_cache) > 200:
            _cache.clear()
        _cache[key] = result
        ins.summary, ins.questions, ins.ai = result[0], result[1] or ins.questions, True
    return ins
