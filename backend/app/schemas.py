"""Pydantic-схемы API строго по контракту фронтенда (frontend/src/api/types.ts).

Входные схемы запрещают лишние поля (extra="forbid") и ограничивают длину строк:
валидация всех входов — первая линия защиты от инъекций и мусора.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Lang = Literal["kk", "ru", "tr", "en"]
UiLang = Literal["kk", "ru"]
TaskType = Literal["med", "meeting", "task"]
TaskIcon = Literal["pill", "doctor", "walk", "food", "water", "call", "sleep", "other"]
EventStatus = Literal["pending", "reminded", "done", "snoozed", "missed"]
ConfirmedBy = Literal["voice", "button", "relative"]
Uncertain = Literal["title", "time", "repeat", "date", "hint"]

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
PHONE = re.compile(r"^\+?[0-9 ()-]{6,20}$")

Short = Annotated[str, Field(max_length=60)]
Text120 = Annotated[str, Field(max_length=120)]
Text200 = Annotated[str, Field(max_length=200)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- повтор

class Repeat(In):
    type: Literal["daily", "weekly", "once"]
    days: list[Annotated[int, Field(ge=1, le=7)]] | None = None
    date: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Repeat:
        if self.type == "weekly" and not self.days:
            raise ValueError("weekly repeat needs days")
        if self.type == "once":
            if not self.date:
                raise ValueError("once repeat needs date")
            date.fromisoformat(self.date)
        return self

    def as_json(self) -> dict[str, Any]:
        if self.type == "weekly":
            return {"type": "weekly", "days": sorted(set(self.days or []))}
        if self.type == "once":
            return {"type": "once", "date": self.date}
        return {"type": "daily"}


def _hhmm(v: str) -> str:
    if not HHMM.match(v):
        raise ValueError("time must be HH:MM")
    return v


def _tz(v: str) -> str:
    try:
        ZoneInfo(v)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("unknown time zone") from exc
    return v


# ---------------------------------------------------------------- вход

EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")


def _email(v: str | None) -> str | None:
    if v is None or v == "":
        return v
    if not EMAIL.match(v):
        raise ValueError("bad email")
    return v.lower()


class AuthCodeIn(In):
    """Вход по коду семьи. Без relative_id и name — ответ WhoOut: «Кто вы?» со списком участников."""

    code: Annotated[str, Field(min_length=4, max_length=12)]
    relative_id: int | None = None
    name: Annotated[str, Field(min_length=1, max_length=60)] | None = None  # новый участник
    relation: Annotated[str, Field(max_length=40)] = ""
    ui_language: UiLang | None = None
    email_ticket: Annotated[str, Field(max_length=512)] | None = None  # из /auth/email/verify


class EmailStartIn(In):
    email: Annotated[str, Field(min_length=5, max_length=254)]
    ui_language: UiLang = "ru"

    _email = field_validator("email")(_email)


class EmailVerifyIn(In):
    email: Annotated[str, Field(min_length=5, max_length=254)]
    code: Annotated[str, Field(min_length=4, max_length=12)]

    _email = field_validator("email")(_email)


class AuthTelegramIn(In):
    init_data: Annotated[str, Field(min_length=10, max_length=8192)]


class LinkTelegramIn(AuthTelegramIn):
    code: Annotated[str, Field(min_length=4, max_length=12)]
    relation: Annotated[str, Field(max_length=40)] = ""


class NewFamilyIn(In):
    elder_name: Annotated[str, Field(min_length=1, max_length=80)]
    language: Lang = "kk"
    relative_name: Annotated[str, Field(min_length=1, max_length=60)]
    relation: Annotated[str, Field(max_length=40)] = ""
    tz: Annotated[str, Field(max_length=64)] = "Asia/Almaty"
    ui_language: UiLang = "ru"
    init_data: Annotated[str, Field(max_length=8192)] | None = None
    consent: bool = True  # фронтенд показывает согласие на экране создания семьи

    _tz = field_validator("tz")(_tz)


class FamilyPatchIn(In):
    elder_name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    elder_photo_url: Annotated[str, Field(max_length=2048)] | None = None
    language: Lang | None = None
    tz: Annotated[str, Field(max_length=64)] | None = None
    notes: Annotated[str, Field(max_length=500)] | None = None
    miss_minutes_urgent: Annotated[int, Field(ge=1, le=240)] | None = None
    miss_minutes_normal: Annotated[int, Field(ge=1, le=240)] | None = None
    offline_minutes: Annotated[int, Field(ge=1, le=240)] | None = None
    demo_mode: bool | None = None
    voice: Voice | None = None
    email: Annotated[str, Field(max_length=254)] | None = None  # моя почта; "" — убрать
    elder_email: Annotated[str, Field(max_length=254)] | None = None  # почта близкого; "" — убрать

    _email = field_validator("email", "elder_email")(_email)
    ui_language: UiLang | None = None
    phone: Annotated[str, Field(max_length=20)] | None = None

    @field_validator("tz")
    @classmethod
    def _check_tz(cls, v: str | None) -> str | None:
        return _tz(v) if v is not None else None

    @field_validator("phone")
    @classmethod
    def _check_phone(cls, v: str | None) -> str | None:
        if v and not PHONE.match(v):
            raise ValueError("invalid phone")
        return v


class TaskIn(In):
    type: TaskType
    icon: TaskIcon = "other"
    title: Annotated[str, Field(min_length=1, max_length=60)]
    hint: Text120 = ""
    photo_url: Annotated[str, Field(max_length=2048)] | None = None
    time: str
    repeat: Repeat
    urgent: bool = False
    active: bool = True
    phrase: Text200 | None = None

    _time = field_validator("time")(_hhmm)


class TaskPatchIn(In):
    type: TaskType | None = None
    icon: TaskIcon | None = None
    title: Annotated[str, Field(min_length=1, max_length=60)] | None = None
    hint: Text120 | None = None
    photo_url: Annotated[str, Field(max_length=2048)] | None = None
    time: str | None = None
    repeat: Repeat | None = None
    urgent: bool | None = None
    active: bool | None = None
    phrase: Text200 | None = None
    regenerate_phrase: bool = False

    @field_validator("time")
    @classmethod
    def _check_time(cls, v: str | None) -> str | None:
        return _hhmm(v) if v is not None else None


class DraftCreateIn(In):
    text: Annotated[str, Field(max_length=4000)] | None = None
    # data:image/...;base64 — только для совместимости с контрактом; проверяется по содержимому.
    image_data_url: Annotated[str, Field(max_length=14_000_000)] | None = None

    @model_validator(mode="after")
    def _one(self) -> DraftCreateIn:
        if not (self.text or self.image_data_url):
            raise ValueError("text or image required")
        return self


class DraftTaskIn(In):
    type: TaskType
    icon: TaskIcon = "other"
    title: Annotated[str, Field(max_length=60)]
    title_relative: Annotated[str, Field(max_length=60)] = ""
    hint: Text120 = ""
    time: Annotated[str, Field(max_length=5)] = ""
    repeat: Repeat
    urgent: bool = False
    phrase: Text200 = ""
    repeat_phrase: Text200 = ""
    uncertain: list[Uncertain] = Field(default_factory=list, max_length=5)

    @field_validator("time")
    @classmethod
    def _check_time(cls, v: str) -> str:
        return _hhmm(v) if v else v


class DraftPatchIn(In):
    tasks: list[DraftTaskIn] | None = Field(default=None, max_length=12)
    answer: Annotated[str, Field(max_length=200)] | None = None


class EventPatchIn(In):
    action: Literal["done", "snooze", "ill_call"]


class CardIn(In):
    name: Annotated[str, Field(min_length=1, max_length=60)]
    relation: Annotated[str, Field(max_length=40)] = ""
    phrase: Text200 = ""
    photo_url: Annotated[str, Field(max_length=2048)] | None = None


class CardPatchIn(In):
    name: Annotated[str, Field(min_length=1, max_length=60)] | None = None
    relation: Annotated[str, Field(max_length=40)] | None = None
    phrase: Text200 | None = None
    photo_url: Annotated[str, Field(max_length=2048)] | None = None


class LocationIn(In):
    lat: Annotated[float, Field(ge=-90, le=90)]
    lng: Annotated[float, Field(ge=-180, le=180)]
    accuracy: Annotated[float, Field(ge=0, le=100_000)] = 0
    battery: Annotated[int, Field(ge=0, le=100)] | None = None
    charging: bool | None = None


class LocationAckOut(Out):
    enabled: bool
    inside: bool | None = None


class GeoPoint(Out):
    lat: float
    lng: float
    accuracy: float
    at: datetime
    battery: int | None = None


class GeoHome(Out):
    lat: float
    lng: float
    radius: int


class GeoOut(Out):
    enabled: bool
    home: GeoHome | None
    last: GeoPoint | None
    inside: bool | None  # None — дом не задан или точек ещё нет
    track: list[GeoPoint]
    home_address: str = ""


class GeoPatchIn(In):
    enabled: bool | None = None
    home_lat: Annotated[float, Field(ge=-90, le=90)] | None = None
    home_lng: Annotated[float, Field(ge=-180, le=180)] | None = None
    radius: Annotated[int, Field(ge=50, le=5000)] | None = None
    clear_home: bool = False
    home_address: Annotated[str, Field(max_length=200)] | None = None


class SosOut(Out):
    notified: int  # скольким родным ушло сообщение; 0 — канала нет ни у кого


class LostIn(In):
    """«Я заблудился»: точка, если экран её знает (карта включена)."""
    lat: Annotated[float, Field(ge=-90, le=90)] | None = None
    lng: Annotated[float, Field(ge=-180, le=180)] | None = None
    accuracy: Annotated[float, Field(ge=0, le=100_000)] = 0


class LostCall(Out):
    name: str
    relation: str
    phone: str


class LostOut(Out):
    notified: int
    elder_name: str
    home_address: str
    home: GeoHome | None  # маршрут домой для прохожего
    calls: list[LostCall]


class MemoryIn(In):
    album: Annotated[str, Field(max_length=40)] = ""
    title: Annotated[str, Field(max_length=80)] = ""
    text: Annotated[str, Field(max_length=1000)] = ""
    year: Annotated[int, Field(ge=1900, le=2100)] | None = None
    photo_url: Annotated[str, Field(max_length=2048)] | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> MemoryIn:
        if not (self.photo_url or self.text or self.title):
            raise ValueError("нужно фото или текст")
        return self


class MemoryPatchIn(In):
    album: Annotated[str, Field(max_length=40)] | None = None
    title: Annotated[str, Field(max_length=80)] | None = None
    text: Annotated[str, Field(max_length=1000)] | None = None
    year: Annotated[int, Field(ge=1900, le=2100)] | None = None
    photo_url: Annotated[str, Field(max_length=2048)] | None = None


class MemoryOut(Out):
    id: int
    album: str
    title: str
    text: str
    year: int | None
    photo_url: str | None
    audio_url: str | None
    author: str | None  # кто из родных добавил
    relative_id: int | None
    created_at: datetime


class SuggestPhraseIn(In):
    name: Annotated[str, Field(min_length=1, max_length=60)]
    relation: Annotated[str, Field(max_length=40)] = ""
    about: Annotated[str, Field(max_length=200)] = ""


Voice = Literal["matilda", "lily", "brian", "abyl"]


class PreviewIn(In):
    text: Annotated[str, Field(min_length=1, max_length=200)]
    voice: Voice | None = None  # прослушать фразу другим голосом до смены голоса семьи


class VoiceOut(Out):
    id: str
    name: str
    gender: Literal["female", "male"]


# ---------------------------------------------------------------- выход

class AuthOut(Out):
    token: str
    need_code: Literal[False] = False


class NeedCodeOut(Out):
    need_code: Literal[True] = True


class EmailTicketOut(NeedCodeOut):
    """Почта подтверждена, но ни к кому не привязана: войдите кодом семьи с этим билетом."""

    email_ticket: str


class WhoRelativeOut(Out):
    id: int
    name: str
    relation: str


class WhoOut(Out):
    """Код семьи верный: выберите себя из участников или войдите как новый."""

    need_who: Literal[True] = True
    elder_name: str
    relatives: list[WhoRelativeOut]


class NewFamilyOut(AuthOut):
    code: str
    elder_token: str


class RelativeOut(Out):
    id: int
    name: str
    relation: str
    telegram_linked: bool
    language: UiLang
    phone: str | None
    email: str | None = None
    notify_order: int


class FamilyOut(Out):
    id: int
    code: str
    elder_name: str
    elder_photo_url: str | None
    language: Lang
    tz: str
    notes: str
    elder_token: str
    last_seen_at: datetime | None
    phone_status: Literal["online", "offline", "never"]
    miss_minutes_urgent: int
    miss_minutes_normal: int
    offline_minutes: int
    demo_mode: bool
    voice: str
    relatives: list[RelativeOut]
    me: RelativeOut
    calendar_url: str = ""  # путь ICS-ленты расписания: /api/calendar/<токен>.ics
    elder_email: str | None = None  # почта близкого: календарь и письма-напоминания


class TaskOut(Out):
    id: int
    type: TaskType
    icon: TaskIcon
    title: str
    hint: str
    photo_url: str | None
    time: str
    repeat: dict[str, Any]
    urgent: bool
    active: bool
    phrase: str
    repeat_phrase: str
    audio_url: str | None


class HistoryItem(Out):
    date: str
    status: EventStatus | None


class TaskDetailOut(TaskOut):
    history: list[HistoryItem]


class EventOut(Out):
    id: int
    task_id: int
    scheduled_at: datetime
    status: EventStatus
    confirmed_at: datetime | None
    confirmed_by: ConfirmedBy | None
    confirmed_by_name: str | None
    reminded_count: int
    snoozed_until: datetime | None
    notified_names: list[str]
    claimed_by_name: str | None
    task: TaskOut


class ScheduleItemOut(Out):
    task: TaskOut
    scheduled_at: datetime
    event: EventOut | None


class TodayOut(Out):
    items: list[ScheduleItemOut]
    missed: list[EventOut]
    next: ScheduleItemOut | None
    days_without_misses: int
    missed_week: int


class DraftOut(Out):
    id: int
    status: Literal["pending", "accepted", "rejected"]
    source_text: str
    tasks: list[dict[str, Any]]
    question: str
    options: list[str]
    reply: str
    reply_lang: Lang
    first_reminder: str | None = None


class CardOut(Out):
    id: int
    name: str
    relation: str
    phrase: str
    photo_url: str | None
    audio_url: str | None
    voice_recorded: bool
    video_url: str | None = None  # видео-кружок родственника
    relative_id: int | None = None  # чья это своя карточка (кружок записывает он сам)


class UrlOut(Out):
    url: str


class AudioUrlOut(Out):
    audio_url: str | None


class PhraseOut(Out):
    phrase: str


class ElderEventOut(Out):
    id: int
    task_id: int
    type: TaskType
    icon: TaskIcon
    title: str
    phrase: str
    hint: str
    photo_url: str | None
    audio_url: str | None
    scheduled_at: datetime
    status: EventStatus
    play: bool
    repeat: bool
    can_snooze: bool


class ElderSoonOut(Out):
    """Предупреждение за 10 и за 5 минут: экран скажет его голосом один раз на каждый ключ."""
    key: str
    task_id: int
    title: str
    at: datetime
    lead: int  # 10 или 5
    text: str
    audio_url: str | None


class ElderSlotOut(Out):
    """Одно дело в ближайшие дни: приложение на телефоне ставит по нему три уведомления."""
    task_id: int
    title: str
    type: str
    at: datetime
    soon_10: str  # «Сәуле апа, 10 минуттан кейін: …»
    soon_5: str
    now: str      # фраза самого напоминания


class ElderScheduleOut(Out):
    elder_name: str
    language: Lang
    tz: str
    slots: list[ElderSlotOut]


class ElderPollOut(Out):
    elder_name: str
    language: Lang
    tz: str
    now: datetime
    event: ElderEventOut | None
    next: dict[str, str] | None
    done_today: list[dict[str, str]]
    snoozed: list[dict[str, str]]
    has_meds: bool
    call: dict[str, str] | None
    geo: bool = False  # семья включила карту: экран присылает местоположение
    outside: bool = False  # вышел за домашнюю зону: на главном экране крупно «Я заблудился»
    soon: ElderSoonOut | None = None  # дело через 10 / 5 минут


class ElderAckOut(Out):
    time: str


class ElderSnoozeOut(Out):
    until: datetime
    minutes: int


class ElderVoiceOut(Out):
    heard: str | None
    intent: Literal["done", "later", "ask_status", "no", "unclear"]
    screen: Literal["done", "snoozed", "reminder", "check", "idle"]
    answer: str
    answer_audio_url: str | None


class ElderCheckOut(Out):
    text: str
    audio_url: str | None


class CompanionMemory(Out):
    id: int
    title: str
    year: int | None
    photo_url: str | None


class CompanionOut(Out):
    """Агент-собеседник: что услышали, ответ голосом, о чём шла речь."""
    heard: str | None
    answer: str
    audio_url: str | None
    known: bool
    topic: str
    distress: bool  # семье ушло сообщение о тревоге
    lost: bool = False  # «где я»: экран предложит кнопку «Мен адасып қалдым»
    memory: CompanionMemory | None


class InsightTask(Out):
    title: str
    total: int
    done: int
    late: int
    missed: int
    rate: int


class InsightWeek(Out):
    start: str
    total: int
    done: int
    missed: int
    late: int
    delay_min: int | None
    questions: int
    distress: int
    outside: int


class InsightSignal(Out):
    kind: str
    text: str
    before: float | None
    now: float | None


class InsightsOut(Out):
    """Сводка для врача за 30 дней и «Ранние признаки» (последняя неделя против трёх предыдущих)."""
    start: str
    end: str
    tasks: list[InsightTask]
    total: int
    done: int
    late: int
    missed: int
    by_relative: int
    weeks: list[InsightWeek]
    signals: list[InsightSignal]
    frequent: list[dict[str, Any]]
    summary: str
    questions: list[str]
    disclaimer: str
    ai: bool


class TalkOut(Out):
    at: datetime
    mode: str
    said: str
    answer: str
    topic: str
    known: bool
    distress: bool


class DoneItemOut(Out):
    task_id: int
    title: str
    scheduled: str
    confirmed: str
    by: ConfirmedBy | None
    by_name: str | None
    date: str
    late: bool = False  # сделано после пропуска или позже срока


class MissedItemOut(Out):
    task_id: int
    title: str
    scheduled: str
    notified: list[str]
    date: str


class DayBarOut(Out):
    date: str
    done: int
    missed: int


class PatternOut(Out):
    kind: Literal["missed_streak", "no_misses", "late", "offline"]
    task_id: int | None
    title: str | None
    count: int
    detail: str


class ReportOut(Out):
    period: Literal["day", "week"]
    start: str
    end: str
    total: int
    done: list[DoneItemOut]
    missed: list[MissedItemOut]
    pending: int
    bars: list[DayBarOut]
    days_without_misses: int
    missed_week: int
    late: int = 0
    patterns: list[PatternOut]
    summary: str | None
    disclaimer: str
