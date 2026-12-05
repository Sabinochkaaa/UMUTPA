"""Вход и выход агентов. Не зависят от SQLAlchemy: сервер перекладывает строки
таблиц в эти классы (поля названы как колонки в ТЗ, раздел «Данные»).

Время событий — aware datetime (UTC или с tz). Время задачи — `time` в поясе семьи.
Повтор — словарь как в jsonb: {"type": "daily"}, {"type": "weekly", "days": [1, 3, 5]}
(1 = понедельник), {"type": "once", "date": "2026-12-09"}.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

TaskType = Literal["med", "meeting", "task"]
EventStatus = Literal["pending", "reminded", "done", "snoozed", "missed"]
ConfirmedBy = Literal["voice", "button", "relative"]


@dataclass
class Family:
    elder_name: str                 # «Сәуле апа» — так к нему обращается голос
    language: str = "kk"            # язык напоминаний: kk, ru, tr, en
    tz: str = "Asia/Almaty"
    notes: str = ""                 # «плохо слышит», «зовём апа»
    id: int | None = None
    last_seen_at: datetime | None = None   # последний сигнал телефона
    miss_minutes_urgent: int = 15
    miss_minutes_normal: int = 30
    offline_minutes: int = 5
    demo_mode: bool = False
    demo_miss_seconds: int = 20
    voice: str = ""                 # голос озвучки (services.tts.VOICES), "" — по умолчанию

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.tz)


@dataclass
class Relative:
    id: int
    name: str
    relation: str = ""              # daughter, son, … (texts.RELATION) или свободный текст
    telegram_id: int | None = None
    language: str = "ru"            # язык интерфейса и сообщений бота: kk / ru
    phone: str | None = None
    notify_order: int = 1
    email: str | None = None        # письма вместо Telegram


@dataclass
class Task:
    id: int
    type: TaskType
    title: str                      # на языке пожилого
    time: time
    repeat: dict = field(default_factory=lambda: {"type": "daily"})
    hint: str = ""                  # «белая коробка на кухне», на языке пожилого
    urgent: bool = False
    active: bool = True
    phrase: str | None = None
    audio_url: str | None = None
    repeat_phrase: str | None = None
    repeat_audio_url: str | None = None
    photo_url: str | None = None


@dataclass
class Event:
    id: int
    task_id: int
    scheduled_at: datetime
    status: EventStatus = "pending"
    confirmed_at: datetime | None = None
    confirmed_by: ConfirmedBy | None = None
    confirmed_by_name: str | None = None      # кто из родственников отметил
    reminded_count: int = 0
    last_reminded_at: datetime | None = None
    snooze_count: int = 0
    round_base: int = 0                        # reminded_count на начало раунда
    snoozed_until: datetime | None = None
    notified: list[int] = field(default_factory=list)   # id родственников, кому сообщили
    notified_at: datetime | None = None
    claimed_by: int | None = None              # кто нажал «Я позвоню»
    phone_online: bool | None = None


@dataclass
class PhoneOutage:
    """Период без сигнала от телефона: для отчётчика."""
    start: datetime
    end: datetime | None
