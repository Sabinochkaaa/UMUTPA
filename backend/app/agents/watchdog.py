"""Агент-дежурный. Работает ТОЛЬКО по правилам, без языковой модели:
оповещение семьи не должно зависеть от внешнего сервиса.

`check()` — чистая функция. Планировщик раз в минуту (в демо чаще) передаёт
открытые события, родственников и время последнего сигнала телефона, получает
список действий и исполняет их: пишет в events, шлёт сообщения через бота.

Правила:
- Повтор: обычная задача — 1 повтор на половине срока; срочная — 2 повтора
  на трети и двух третях срока.
- Срок вышел → статус «пропущено», сообщение первому родственнику по порядку.
- Никто не нажал «Я позвоню» / «Уже сделано» за ESCALATE_* → следующему.
- Отложенное событие снова звучит в snoozed_until, срок считается от него.
- Телефон молчит дольше offline_minutes → «Телефон не на связи» всем,
  вернулся → «Телефон снова на связи».
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from ..bot import texts as bt
from . import texts
from .types import Event, Family, Relative, Task

ESCALATE_URGENT = timedelta(minutes=10)
ESCALATE_NORMAL = timedelta(minutes=15)
DEMO_ESCALATE = timedelta(seconds=30)
DEMO_OFFLINE = timedelta(seconds=60)
MISSED_CARD_TTL = timedelta(hours=2)   # сколько пропущенное ещё висит у пожилого


@dataclass
class Button:
    kind: Literal["ill_call", "already_done", "snooze", "open"]
    text: str
    start_param: str | None = None     # для «Открыть»: task_<id>


@dataclass
class Notify:
    relative_id: int
    telegram_id: int | None
    text: str
    kind: Literal["missed", "escalated", "offline", "online", "late_done"]
    event_id: int | None = None
    buttons: list[Button] = field(default_factory=list)
    email: str | None = None        # нет Telegram — письмо на почту


@dataclass
class RemindAgain:
    """reminded_count += 1, last_reminded_at = now, status = reminded.
    poll отдаёт play: true и repeat_audio_url (если повтор не первый показ)."""
    event_id: int


@dataclass
class MarkMissed:
    event_id: int


@dataclass
class SetNotified:
    """Добавить relative_id в events.notified, notified_at = now."""
    event_id: int
    relative_id: int


@dataclass
class SetPhoneAlert:
    """families.phone_alerted: True — сообщили «не на связи», False — сняли."""
    alerted: bool


Action = RemindAgain | MarkMissed | Notify | SetNotified | SetPhoneAlert


def miss_after(family: Family, task: Task) -> timedelta:
    if family.demo_mode:
        return timedelta(seconds=family.demo_miss_seconds)
    return timedelta(minutes=family.miss_minutes_urgent if task.urgent else family.miss_minutes_normal)


def repeat_points(family: Family, task: Task) -> list[timedelta]:
    m = miss_after(family, task)
    return [m / 3, m * 2 / 3] if task.urgent else [m / 2]


def escalate_after(family: Family, task: Task) -> timedelta:
    if family.demo_mode:
        return DEMO_ESCALATE
    return ESCALATE_URGENT if task.urgent else ESCALATE_NORMAL


def offline_after(family: Family) -> timedelta:
    return DEMO_OFFLINE if family.demo_mode else timedelta(minutes=family.offline_minutes)


def phone_online(family: Family, now: datetime) -> bool:
    return family.last_seen_at is not None and now - family.last_seen_at <= offline_after(family)


def _start(e: Event) -> datetime:
    return e.snoozed_until or e.scheduled_at


def _missed_buttons(lang: str, event: Event, task: Task) -> list[Button]:
    return [
        Button("ill_call", bt.t(lang, "btn_ill_call")),
        Button("already_done", bt.t(lang, "btn_already_done")),
        Button("snooze", bt.t(lang, "btn_snooze")),
        Button("open", bt.t(lang, "btn_open"), f"task_{task.id}"),
    ]


def missed_text(family: Family, task: Task, event: Event, lang: str, now: datetime) -> str:
    n = event.reminded_count
    return bt.t(
        lang, "missed", task=task.title,
        time=texts.fmt_hhmm(event.scheduled_at.astimezone(family.zone)),
        elder=family.elder_name, n=n, times=bt.ru_times(n),
        phone=bt.t(lang, "phone_on" if phone_online(family, now) else "phone_off"),
    )


def check(family: Family, tasks: list[Task], open_events: list[Event], relatives: list[Relative],
          now: datetime, phone_alerted: bool = False) -> list[Action]:
    """open_events: статусы pending, reminded, snoozed и missed за последние 2 часа."""
    by_id = {t.id: t for t in tasks}
    chain = sorted((r for r in relatives if r.telegram_id or r.email), key=lambda r: r.notify_order)
    actions: list[Action] = []

    for e in open_events:
        task = by_id.get(e.task_id)
        if task is None:
            continue
        start = _start(e)
        if now < start:
            continue  # ещё не время или отложено

        if e.status == "snoozed":
            # Время отложенного пришло: звучит снова, отсчёт заново от snoozed_until.
            actions.append(RemindAgain(e.id))
            continue

        if e.status in ("pending", "reminded"):
            elapsed = now - start
            if elapsed >= miss_after(family, task):
                actions.append(MarkMissed(e.id))
                if chain:
                    first = chain[0]
                    actions.append(Notify(first.id, first.telegram_id,
                                          missed_text(family, task, e, first.language, now),
                                          "missed", e.id, _missed_buttons(first.language, e, task), email=first.email))
                    actions.append(SetNotified(e.id, first.id))
                continue
            # повторы: сколько точек повтора уже пройдено против сколько раз напомнили сверх первого
            due = sum(1 for p in repeat_points(family, task) if elapsed >= p)
            # считаем в текущем раунде: после «Позже» повторы идут заново, а не через 30 минут тишины
            if e.status == "reminded" and (e.reminded_count - e.round_base) - 1 < due:
                actions.append(RemindAgain(e.id))
            continue

        if e.status == "missed" and e.claimed_by is None and e.notified_at is not None:
            if now - e.notified_at >= escalate_after(family, task):
                nxt = next((r for r in chain if r.id not in e.notified), None)
                if nxt is not None:
                    minutes = max(1, round((now - e.notified_at).total_seconds() / 60))
                    text = (bt.t(nxt.language, "escalated", n=minutes) + "\n\n"
                            + missed_text(family, task, e, nxt.language, now))
                    actions.append(Notify(nxt.id, nxt.telegram_id, text, "escalated", e.id,
                                          _missed_buttons(nxt.language, e, task), email=nxt.email))
                    actions.append(SetNotified(e.id, nxt.id))

    # контроль связи
    if family.last_seen_at is not None:
        online = phone_online(family, now)
        if not online and not phone_alerted:
            seen = texts.fmt_hhmm(family.last_seen_at.astimezone(family.zone))
            for r in chain:
                actions.append(Notify(r.id, r.telegram_id,
                                      bt.t(r.language, "offline", elder=family.elder_name, time=seen), "offline",
                                      email=r.email))
            actions.append(SetPhoneAlert(True))
        elif online and phone_alerted:
            for r in chain:
                actions.append(Notify(r.id, r.telegram_id,
                                      bt.t(r.language, "online", elder=family.elder_name), "online", email=r.email))
            actions.append(SetPhoneAlert(False))
    return actions


def elder_open_event(events: list[Event], now: datetime) -> Event | None:
    """Что показывать пожилому: самое раннее открытое событие. Пропущенное висит
    до следующей задачи, но не дольше 2 часов."""
    live = [e for e in events if e.status in ("pending", "reminded") and _start(e) <= now]
    if live:
        return min(live, key=_start)
    missed = [e for e in events if e.status == "missed" and now - e.scheduled_at <= MISSED_CARD_TTL]
    return max(missed, key=lambda e: e.scheduled_at) if missed else None


def late_done(family: Family, task: Task, event: Event, relatives: list[Relative],
              now: datetime) -> list[Notify]:
    """Пожилой нажал «Готово» после пропуска: семья узнаёт, что сделано с опозданием."""
    t = texts.fmt_time(now.astimezone(family.zone))
    return [Notify(r.id, r.telegram_id, bt.t(r.language, "late_done", task=task.title, time=t),
                   "late_done", event.id, email=r.email)
            for r in relatives if (r.telegram_id or r.email) and r.id in event.notified]


def reaction_text(kind: Literal["ill_call", "already_done", "snooze"], relative: Relative,
                  family: Family, now: datetime, snooze_until: datetime | None = None,
                  lang: str | None = None) -> str:
    """Строка, которой бот дополняет сообщение о пропуске у ВСЕХ, кому оно ушло.
    relative — кто нажал; lang — язык получателя (по умолчанию язык нажавшего)."""
    lang = lang or relative.language
    t = texts.fmt_time(now.astimezone(family.zone))
    if kind == "ill_call":
        return bt.t(lang, "r_call", name=relative.name, time=t)
    if kind == "already_done":
        return bt.t(lang, "r_done", name=relative.name, time=t)
    until = texts.fmt_time((snooze_until or now).astimezone(family.zone))
    return bt.t(lang, "r_snooze", name=relative.name, time=until)
