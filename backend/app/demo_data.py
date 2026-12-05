"""Демо-семья и события за неделю (раздел 10 «Структуры и контента»).

Чистые данные без базы: seed_demo.py вставляет их в таблицы. Те же данные
используют тесты агентов. Ожидаемый вывод отчётчика: «Вечерние таблетки
пропущены три дня подряд. Утренний приём без пропусков всю неделю.
Позавчера вечером телефон был не на связи 45 минут.»
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from .agents.schedule import occurs_on, slot_utc
from .agents.types import Event, Family, PhoneOutage, Relative, Task

FAMILY_CODE = "7K2Q9M"
ELDER_PHOTO = "/demo/saule.webp"  # картинки лежат во frontend/public/demo
PILL_PHOTO = "/demo/pill-box.webp"


def family() -> Family:
    return Family(
        id=1, elder_name="Сәуле апа", language="kk", tz="Asia/Almaty",
        notes="нашар естиді, баяу сөйлеңіз; апа деп атаймыз (плохо слышит, говорить медленно; зовём апа)",
        demo_mode=True, demo_miss_seconds=20,
    )


def relatives() -> list[Relative]:
    return [
        Relative(1, "Айгүл", "daughter", telegram_id=None, language="kk", phone="+77000000001", notify_order=1),
        Relative(2, "Ерлан", "son", telegram_id=None, language="ru", phone="+77000000002", notify_order=2),
    ]


def _next_wednesday(today: date) -> date:
    days = (2 - today.weekday()) % 7 or 7
    return today + timedelta(days=days)


def tasks(today: date) -> list[Task]:
    """today — локальная дата семьи. Терапевт: ближайшая среда."""
    return [
        Task(1, "med", "Қысым дәрісі", time(9, 0), {"type": "daily"}, "Ақ қорап асүйде", urgent=True),
        Task(2, "task", "Су ішу", time(11, 0), {"type": "daily"}),
        Task(3, "task", "Түскі ас", time(13, 0), {"type": "daily"}),
        Task(4, "task", "Су ішу", time(16, 0), {"type": "daily"}),
        Task(5, "task", "Серуен", time(17, 0), {"type": "daily"}, "Айгүлмен бірге"),
        Task(6, "med", "Кешкі дәрі", time(21, 0), {"type": "daily"}, "Көк қорап тумбочкада", urgent=True),
        Task(7, "meeting", "Терапевт", time(15, 0),
             {"type": "once", "date": _next_wednesday(today).isoformat()}, "Емхана №4, 12-кабинет"),
    ]


# Перевод для русскоязычной демо-семьи и для подписи в кабинете.
TITLES_RU = {1: "Таблетка от давления", 2: "Выпить воды", 3: "Обед", 4: "Выпить воды",
             5: "Прогулка", 6: "Вечерние таблетки", 7: "Врач-терапевт"}
HINTS_RU = {1: "Белая коробка на кухне", 5: "Вместе с Айгуль", 6: "Синяя коробка на тумбочке",
            7: "Поликлиника №4, кабинет 12"}

CARDS = [
    {"name": "Айгүл", "photo": "/demo/aigul.webp", "relation": "daughter", "phrase_kk": "Айгүл, сіздің қызыңыз. Астанада тұрады.",
     "phrase_ru": "Айгуль, ваша дочь. Живёт в Астане.", "voice": "recorded"},
    {"name": "Ерлан", "photo": "/demo/erlan.webp", "relation": "son", "phrase_kk": "Ерлан, сіздің ұлыңыз. Алматыда тұрады.",
     "phrase_ru": "Ерлан, ваш сын. Живёт в Алматы.", "voice": "tts"},
    {"name": "Дана", "photo": "/demo/dana.webp", "relation": "granddaughter", "phrase_kk": "Дана, сіздің немереңіз. Мектепте оқиды.",
     "phrase_ru": "Дана, ваша внучка. Учится в школе.", "voice": "tts"},
    {"name": "Гүлнар", "photo": "/demo/gulnar.webp", "relation": "neighbor", "phrase_kk": "Гүлнар, сіздің көршіңіз. Қарсы пәтерде тұрады.",
     "phrase_ru": "Гульнар, ваша соседка. Живёт в квартире напротив.", "voice": "tts"},
]


def week_events(now: datetime) -> tuple[list[Event], list[PhoneOutage]]:
    """События за 6 прошедших дней + сегодня до `now`. Сегодня всё по плану,
    кроме ещё не наступившего."""
    fam = family()
    tz = fam.zone
    today = now.astimezone(tz).date()
    ts = tasks(today)
    events: list[Event] = []
    eid = 0
    evening_today = slot_utc(ts[5], today, tz) <= now
    last_evening = today if evening_today else today - timedelta(days=1)
    for back in range(6, -1, -1):
        day = today - timedelta(days=back)
        idx = 6 - back  # 0 … 6, сегодня = 6
        for t in ts:
            if not occurs_on(t, day):
                continue
            at = slot_utc(t, day, tz)
            if at > now:
                continue
            eid += 1
            e = Event(eid, t.id, at, status="done", reminded_count=1)
            if t.id == 1:  # утренняя таблетка: все 7 дней, 9:02–9:20, 5 кнопкой, 2 голосом
                e.confirmed_at = at + timedelta(minutes=[2, 5, 20, 7, 3, 12, 5][idx])
                e.confirmed_by = "voice" if idx in (1, 4) else "button"
            elif t.id in (2, 4):  # вода: 10 из 14 (пропуски в днях 0 и 3)
                if idx in (0, 3):
                    e.status = "missed"
                else:
                    e.confirmed_at, e.confirmed_by = at + timedelta(minutes=10), "button"
            elif t.id == 3:
                e.confirmed_at, e.confirmed_by = at + timedelta(minutes=10), "button"
            elif t.id == 5:  # прогулка: пропуски во вторник и четверг, один раз «Уже сделано» Ерлана
                wd = day.weekday()
                if wd in (1, 3):
                    e.status = "missed"
                    e.notified = [1]
                elif wd == 5:
                    e.confirmed_at, e.confirmed_by, e.confirmed_by_name = at + timedelta(minutes=40), "relative", "Ерлан"
                else:
                    e.confirmed_at, e.confirmed_by = at + timedelta(minutes=8), "voice"
            elif t.id == 6:  # вечерние: первые 4 дня сделано, последние 3 подряд пропущено
                lag = (last_evening - day).days  # 0, 1, 2 — последние три вечера
                if lag <= 2:
                    e.status, e.reminded_count = "missed", 2
                    e.notified = [1, 2] if lag == 1 else [1]
                    e.claimed_by = 1 if lag == 0 else None  # Айгүл нажала «Я позвоню»
                else:
                    e.confirmed_at, e.confirmed_by = at + timedelta(minutes=6), "button"
            if e.status == "missed":
                e.confirmed_at = None
                e.confirmed_by = None
                e.notified_at = at + timedelta(minutes=15)
            events.append(e)
    # позавчера 19:10–19:55 телефон не на связи
    day = today - timedelta(days=2)
    start = datetime.combine(day, time(19, 10), tzinfo=tz).astimezone(UTC)
    outage = PhoneOutage(start, start + timedelta(minutes=45))
    return events, [outage]
