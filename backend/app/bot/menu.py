"""Меню бота: постоянные кнопки внизу чата, календарь и экраны дня и задач.

Чистые функции без базы: собирают текст и кнопки. callback_data короткие
(Telegram ограничивает их 64 байтами):

- ``c:m:2026-12``     — месяц календаря;
- ``c:d:2026-12-09``  — день: что запланировано и что сделано;
- ``c:a:2026-12-09``  — добавить напоминание на этот день;
- ``s:<task>:<unix>`` — отметить слот задачи как сделанный;
- ``t:r|off|on:<id>`` — задачи: напомнить сейчас, выключить, включить;
- ``n``               — пустая кнопка (заголовки календаря).
"""

from __future__ import annotations

import calendar
from datetime import date, datetime

from app.agents import schedule as sched
from app.agents import texts
from app.agents.types import Event, Family, Task
from app.services.telegram import Btn

MONTH_NOM = {
    "ru": ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь",
           "Ноябрь", "Декабрь"],
    "kk": ["Қаңтар", "Ақпан", "Наурыз", "Сәуір", "Мамыр", "Маусым", "Шілде", "Тамыз", "Қыркүйек", "Қазан",
           "Қараша", "Желтоқсан"],
}

MENU = {
    "ru": {"today": "📅 Сегодня", "calendar": "🗓 Календарь", "tasks": "📋 Задачи", "report": "📊 Отчёт"},
    "kk": {"today": "📅 Бүгін", "calendar": "🗓 Күнтізбе", "tasks": "📋 Тапсырмалар", "report": "📊 Есеп"},
}

PLACEHOLDER = {
    "ru": "Напишите или скажите голосом, что напомнить",
    "kk": "Не еске салу керегін жазыңыз немесе айтыңыз",
}

STATUS_ICON = {"done": "✅", "missed": "❌", "snoozed": "⏰"}


def ui(lang: str | None) -> str:
    return "kk" if lang == "kk" else "ru"


def menu_action(text: str) -> str | None:
    """Текст нажатой кнопки меню (на любом из двух языков) → действие."""
    for labels in MENU.values():
        for action, label in labels.items():
            if text == label:
                return action
    return None


def reply_keyboard(lang: str) -> dict:
    m = MENU[ui(lang)]
    return {"keyboard": [[{"text": m["today"]}, {"text": m["calendar"]}],
                         [{"text": m["tasks"]}, {"text": m["report"]}]],
            "resize_keyboard": True, "is_persistent": True, "input_field_placeholder": PLACEHOLDER[ui(lang)]}


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + delta
    return idx // 12, idx % 12 + 1


def parse_month(value: str) -> tuple[int, int] | None:
    try:
        y, mo = value.split("-")
        year, month = int(y), int(mo)
    except ValueError:
        return None
    return (year, month) if 2000 <= year <= 2100 and 1 <= month <= 12 else None


def parse_day(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def month_view(year: int, month: int, today: date, lang: str) -> tuple[str, list[list[Btn]]]:
    """Сетка месяца: пн–вс, сегодня в «·7·», прошлые месяцы тоже доступны для истории."""
    lang = ui(lang)
    title = f"{MONTH_NOM[lang][month - 1]} {year}"
    py, pm = shift_month(year, month, -1)
    ny, nm = shift_month(year, month, 1)
    rows = [[Btn("‹", callback_data=f"c:m:{py}-{pm:02d}"), Btn(title, callback_data="n"),
             Btn("›", callback_data=f"c:m:{ny}-{nm:02d}")],
            [Btn(d, callback_data="n") for d in texts.WEEKDAY_SHORT[lang]]]
    for week in calendar.Calendar(firstweekday=0).monthdayscalendar(year, month):
        row = []
        for day in week:
            if day == 0:
                row.append(Btn(" ", callback_data="n"))
                continue
            d = date(year, month, day)
            label = f"·{day}·" if d == today else str(day)
            row.append(Btn(label, callback_data=f"c:d:{d.isoformat()}"))
        rows.append(row)
    head = "🗓 Выберите день" if lang == "ru" else "🗓 Күнді таңдаңыз"
    return head, rows


def day_view(family: Family, day: date, tasks: list[Task], events: list[Event], now: datetime,
             lang: str) -> tuple[str, list[list[Btn]]]:
    """Дела на день: статус по событиям, кнопки «сделано» для сегодня и прошлого, добавление для будущего."""
    lang = ui(lang)
    zone = family.zone
    today = now.astimezone(zone).date()
    start = datetime.combine(day, datetime.min.time(), tzinfo=zone)
    end = datetime.combine(date.fromordinal(day.toordinal() + 1), datetime.min.time(), tzinfo=zone)
    slots = sched.slots_between([t for t in tasks if t.active], family, start, end)
    by_slot = {(e.task_id, e.scheduled_at): e for e in events}
    local = start
    head = f"{texts.date_line(local, lang, with_part=False)} · {family.elder_name}"
    lines = [head]
    rows: list[list[Btn]] = []
    if not slots:
        lines.append("Дел нет." if lang == "ru" else "Іс жоқ.")
    for task, at in slots:
        e = by_slot.get((task.id, at))
        hhmm = texts.fmt_hhmm(at.astimezone(zone))
        status = e.status if e else None
        icon = STATUS_ICON.get(status or "", "⏳")
        lines.append(f"{icon} {hhmm} {task.title}")
        if status != "done" and day <= today:
            rows.append([Btn(f"✅ {hhmm} {task.title}", callback_data=f"s:{task.id}:{int(at.timestamp())}")])
    nav = [Btn("‹ " + ("Календарь" if lang == "ru" else "Күнтізбе"), callback_data=f"c:m:{day.year}-{day.month:02d}")]
    if day >= today:
        nav.append(Btn("➕ " + ("Напоминание" if lang == "ru" else "Еске салу"),
                       callback_data=f"c:a:{day.isoformat()}"))
    rows.append(nav)
    if day == today and any(r[0].callback_data and r[0].callback_data.startswith("s:") for r in rows):
        lines.append("")
        lines.append("Нажмите на дело, чтобы отметить его сделанным." if lang == "ru"
                     else "Орындалды деп белгілеу үшін іске басыңыз.")
    return "\n".join(lines), rows


def tasks_view(family: Family, tasks: list[Task], lang: str) -> tuple[str, list[list[Btn]]]:
    lang = ui(lang)
    if not tasks:
        return ("Задач пока нет. Напишите или скажите голосом, что и когда напомнить." if lang == "ru"
                else "Әзірге тапсырма жоқ. Не және қашан еске салу керегін жазыңыз немесе айтыңыз."), []
    lines = ["📋 Задачи" if lang == "ru" else "📋 Тапсырмалар"]
    rows: list[list[Btn]] = []
    for t in sorted(tasks, key=lambda x: (not x.active, x.time))[:15]:
        mark = "" if t.active else (" · выключена" if lang == "ru" else " · өшірулі")
        lines.append(f"{'🔔' if t.active else '💤'} {texts.fmt_hhmm(t.time)} {t.title} · "
                     f"{sched.format_repeat(t.repeat, lang)}{mark}")
        short = t.title[:22]
        if t.active:
            rows.append([Btn(f"🔔 {short}", callback_data=f"t:r:{t.id}"), Btn("⏸", callback_data=f"t:off:{t.id}")])
        else:
            rows.append([Btn(f"▶ {short}", callback_data=f"t:on:{t.id}")])
    lines.append("")
    lines.append("🔔 — напомнить сейчас, ⏸ — выключить." if lang == "ru"
                 else "🔔 — қазір еске салу, ⏸ — өшіру.")
    return "\n".join(lines), rows


def add_prompt(day: date, lang: str) -> str:
    lang = ui(lang)
    when = f"{day.day} {texts.MONTH[lang][day.month - 1]}"
    if lang == "kk":
        return f"{when} күні не еске салу керек? Жазыңыз немесе дауыспен айтыңыз. Мысалы: «15:00-де дәрігерге қоңырау шалу»."
    return f"Что напомнить на {when}? Напишите или скажите голосом. Например: «в 15:00 позвонить врачу»."


def date_prefix(day: date) -> str:
    """Подсказка агенту разбора: дата, выбранная в календаре."""
    return f"[Selected date: {day.isoformat()}; it is a one-time task on this date unless said otherwise] "
