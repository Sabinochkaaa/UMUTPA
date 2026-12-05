"""Модели данных по разделу «Данные» ТЗ v4 + поля из docs/AI_BACKEND.md + служебные таблицы.

Время событий — timestamptz (UTC), время задачи — time в поясе семьи.
Чувствительные поля шифруются (EncryptedText), файлы хранятся ключами Storage (*_key).
У каждой таблицы с данными семьи есть family_id: по нему фильтруются запросы и RLS-политики.
"""

from __future__ import annotations

from datetime import datetime, time
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.core.crypto import cipher
from app.db.base import Base


class EncryptedText(TypeDecorator[str]):
    """Текст, зашифрованный Fernet в приложении. В БД и бэкапах — только шифртекст."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Any) -> str | None:
        if value is None or value == "":
            return value
        return cipher().encrypt(value)

    def process_result_value(self, value: str | None, dialect: Any) -> str | None:
        if value is None or value == "":
            return value
        return cipher().decrypt(value)


TZ = DateTime(timezone=True)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), onupdate=func.now())


class Family(TimestampMixin, Base):
    __tablename__ = "families"
    __table_args__ = (
        CheckConstraint("language IN ('kk','ru','tr','en')", name="language"),
        CheckConstraint("miss_minutes_urgent BETWEEN 1 AND 240", name="miss_urgent"),
        CheckConstraint("miss_minutes_normal BETWEEN 1 AND 240", name="miss_normal"),
        CheckConstraint("offline_minutes BETWEEN 1 AND 240", name="offline"),
        CheckConstraint("demo_miss_seconds BETWEEN 5 AND 600", name="demo_miss"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(6), unique=True)
    elder_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    elder_token_enc: Mapped[str] = mapped_column(EncryptedText)
    elder_name: Mapped[str] = mapped_column(String(80))
    elder_photo_key: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(2), default="kk")
    tz: Mapped[str] = mapped_column(String(64), default="Asia/Almaty")
    notes: Mapped[str] = mapped_column(EncryptedText, default="")
    chat_id: Mapped[int | None] = mapped_column(BigInteger)  # семейная группа в Telegram
    last_seen_at: Mapped[datetime | None] = mapped_column(TZ)
    phone_alerted: Mapped[bool] = mapped_column(Boolean, default=False)
    # Карта: включает семья; дом — «lat,lng» (зашифровано), радиус в метрах
    geo_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    geo_home: Mapped[str | None] = mapped_column(EncryptedText)
    geo_radius: Mapped[int] = mapped_column(Integer, default=300, server_default="300")
    geo_alerted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    battery_alerted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    home_address: Mapped[str | None] = mapped_column(EncryptedText)  # экран «Я заблудился» показывает прохожим
    miss_minutes_urgent: Mapped[int] = mapped_column(SmallInteger, default=15)
    miss_minutes_normal: Mapped[int] = mapped_column(SmallInteger, default=30)
    offline_minutes: Mapped[int] = mapped_column(SmallInteger, default=5)
    demo_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    elder_email: Mapped[str | None] = mapped_column(EncryptedText)  # календарь и письма-напоминания близкому
    voice: Mapped[str | None] = mapped_column(String(20))  # голос озвучки (services.tts.VOICES)
    demo_miss_seconds: Mapped[int] = mapped_column(SmallInteger, default=20)
    consent_at: Mapped[datetime | None] = mapped_column(TZ)  # согласие на обработку данных

    relatives: Mapped[list[Relative]] = relationship(back_populates="family", order_by="Relative.notify_order",
                                                     lazy="selectin", cascade="all, delete-orphan",
                                                     passive_deletes=True)


class Relative(TimestampMixin, Base):
    __tablename__ = "relatives"
    __table_args__ = (
        CheckConstraint("language IN ('kk','ru')", name="language"),
        Index("ix_relatives_family_id", "family_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    relation: Mapped[str] = mapped_column(String(40), default="")
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    language: Mapped[str] = mapped_column(String(2), default="ru")
    phone: Mapped[str | None] = mapped_column(EncryptedText)
    notify_order: Mapped[int] = mapped_column(SmallInteger, default=1)
    email: Mapped[str | None] = mapped_column(EncryptedText)  # вход по почте и письма вместо Telegram
    email_hash: Mapped[str | None] = mapped_column(String(64), unique=True)

    family: Mapped[Family] = relationship(back_populates="relatives")


class Task(TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("type IN ('med','meeting','task')", name="type"),
        Index("ix_tasks_family_active", "family_id", "active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(10))
    icon: Mapped[str] = mapped_column(String(10), default="other")
    title: Mapped[str] = mapped_column(String(60))
    hint: Mapped[str] = mapped_column(String(120), default="")
    photo_key: Mapped[str | None] = mapped_column(Text)
    time: Mapped[time] = mapped_column(Time)
    repeat: Mapped[dict[str, Any]] = mapped_column(JSONB, default=lambda: {"type": "daily"})
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    phrase: Mapped[str] = mapped_column(String(200), default="")
    repeat_phrase: Mapped[str] = mapped_column(String(200), default="")
    audio_key: Mapped[str | None] = mapped_column(Text)
    repeat_audio_key: Mapped[str | None] = mapped_column(Text)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("task_id", "scheduled_at", name="uq_events_task_slot"),
        CheckConstraint("status IN ('pending','reminded','done','snoozed','missed')", name="status"),
        CheckConstraint("confirmed_by IS NULL OR confirmed_by IN ('voice','button','relative')", name="confirmed_by"),
        Index("ix_events_family_scheduled", "family_id", "scheduled_at"),
        # Открытые события для планировщика.
        Index("ix_events_open", "status", "scheduled_at",
              postgresql_where=text("status IN ('pending','reminded','snoozed','missed')")),
        Index("ix_events_claimed_by", "claimed_by"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))
    scheduled_at: Mapped[datetime] = mapped_column(TZ)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    confirmed_at: Mapped[datetime | None] = mapped_column(TZ)
    confirmed_by: Mapped[str | None] = mapped_column(String(10))
    confirmed_by_name: Mapped[str | None] = mapped_column(String(60))
    reminded_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    last_reminded_at: Mapped[datetime | None] = mapped_column(TZ)
    play_pending: Mapped[bool] = mapped_column(Boolean, default=False)
    snooze_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    # reminded_count на начало текущего раунда (после «Позже» повторы считаются заново)
    round_base: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    snoozed_until: Mapped[datetime | None] = mapped_column(TZ)
    notified: Mapped[list[int]] = mapped_column(ARRAY(BigInteger), default=list)
    notified_at: Mapped[datetime | None] = mapped_column(TZ)
    claimed_by: Mapped[int | None] = mapped_column(ForeignKey("relatives.id", ondelete="SET NULL"))
    phone_online: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())

    task: Mapped[Task] = relationship(lazy="joined")


class PeopleCard(TimestampMixin, Base):
    __tablename__ = "people_cards"
    __table_args__ = (
        Index("ix_people_cards_family_id", "family_id"),
        UniqueConstraint("relative_id", name="uq_people_cards_relative_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    relation: Mapped[str] = mapped_column(String(40), default="")
    phrase: Mapped[str] = mapped_column(String(200), default="")
    photo_key: Mapped[str | None] = mapped_column(Text)
    audio_key: Mapped[str | None] = mapped_column(Text)
    voice_recorded: Mapped[bool] = mapped_column(Boolean, default=False)
    video_key: Mapped[str | None] = mapped_column(Text)  # видео-кружок родственника (Telegram video_note)
    # Своя карточка родственника: он сам записывает кружок, чтобы пожилой узнавал его лицо
    relative_id: Mapped[int | None] = mapped_column(ForeignKey("relatives.id", ondelete="SET NULL"))


class Location(Base):
    """Точка с телефона близкого: «lat,lng,точность» зашифрованы. Хранятся 2 суток."""

    __tablename__ = "locations"
    __table_args__ = (Index("ix_locations_family_at", "family_id", "at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    at: Mapped[datetime] = mapped_column(TZ)
    point: Mapped[str] = mapped_column(EncryptedText)
    battery: Mapped[int | None] = mapped_column(SmallInteger)


class Memory(TimestampMixin, Base):
    """«О себе»: фото и заметки о жизни близкого. Добавляют родственники, близкий листает альбомы."""

    __tablename__ = "memories"
    __table_args__ = (Index("ix_memories_family_id", "family_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    relative_id: Mapped[int | None] = mapped_column(ForeignKey("relatives.id", ondelete="SET NULL"))
    album: Mapped[str] = mapped_column(EncryptedText, default="")
    title: Mapped[str] = mapped_column(EncryptedText, default="")
    text: Mapped[str] = mapped_column(EncryptedText, default="")
    year: Mapped[int | None] = mapped_column(SmallInteger)
    photo_key: Mapped[str | None] = mapped_column(Text)
    audio_key: Mapped[str | None] = mapped_column(Text)  # озвучка заметки голосом семьи


class ElderTalk(Base):
    """Вопрос близкого или реплика разговора и ответ агента-собеседника. Текст зашифрован.
    По ним семья видит, о чём спрашивали, а «Ранние признаки» — сколько раз за день."""

    __tablename__ = "elder_talks"
    __table_args__ = (Index("ix_elder_talks_family_at", "family_id", "at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    at: Mapped[datetime] = mapped_column(TZ)
    mode: Mapped[str] = mapped_column(String(10))  # ask | talk
    said: Mapped[str] = mapped_column(EncryptedText, default="")
    answer: Mapped[str] = mapped_column(EncryptedText, default="")
    topic: Mapped[str] = mapped_column(String(20), default="other")
    known: Mapped[bool] = mapped_column(Boolean, default=True)
    distress: Mapped[bool] = mapped_column(Boolean, default=False)


class Draft(TimestampMixin, Base):
    __tablename__ = "drafts"
    __table_args__ = (
        CheckConstraint("status IN ('pending','accepted','rejected')", name="status"),
        Index("ix_drafts_family_id", "family_id"),
        Index("ix_drafts_relative_id", "relative_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    relative_id: Mapped[int | None] = mapped_column(ForeignKey("relatives.id", ondelete="SET NULL"))
    source_text: Mapped[str] = mapped_column(EncryptedText, default="")
    parsed: Mapped[dict[str, Any]] = mapped_column(JSONB)  # agents.intake.Draft.to_json()
    status: Mapped[str] = mapped_column(String(10), default="pending")
    first_reminder: Mapped[str | None] = mapped_column(String(40))


class PhoneOutage(Base):
    __tablename__ = "phone_outages"
    __table_args__ = (Index("ix_phone_outages_family_started", "family_id", "started_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(TZ)
    ended_at: Mapped[datetime | None] = mapped_column(TZ)


class Notification(Base):
    """Outbox: сообщение в Telegram пишется в БД в той же транзакции, что и изменение события,
    и отправляется отдельно с ретраями. dedupe_key исключает дубли при повторном запуске."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("status IN ('pending','sent','failed')", name="status"),
        Index("ix_notifications_due", "status", "next_attempt_at", postgresql_where=text("status = 'pending'")),
        Index("ix_notifications_family_id", "family_id"),
        Index("ix_notifications_event_id", "event_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    dedupe_key: Mapped[str] = mapped_column(String(120), unique=True)
    relative_id: Mapped[int | None] = mapped_column(ForeignKey("relatives.id", ondelete="CASCADE"))
    chat_id: Mapped[int | None] = mapped_column(BigInteger)  # Telegram; для письма — None
    channel: Mapped[str] = mapped_column(String(10), default="tg", server_default="tg")  # tg | email
    kind: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(EncryptedText)
    buttons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(TZ)
    message_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class ProcessedUpdate(Base):
    """Идемпотентность webhook: update_id Telegram обрабатывается один раз."""

    __tablename__ = "processed_updates"

    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    received_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class AuditLog(Base):
    """Аудит критичных действий. Без персональных данных: только идентификаторы и тип действия."""

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_family_created", "family_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int | None] = mapped_column(BigInteger)  # без FK: запись переживает удаление семьи
    actor_type: Mapped[str] = mapped_column(String(10))   # relative, elder, bot, system
    actor_id: Mapped[int | None] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(40))
    target_type: Mapped[str | None] = mapped_column(String(20))
    target_id: Mapped[int | None] = mapped_column(BigInteger)
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class SchedulerState(Base):
    """Heartbeat планировщика: время последнего успешного прогона для алертов."""

    __tablename__ = "scheduler_state"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    last_run_at: Mapped[datetime | None] = mapped_column(TZ)
    last_success_at: Mapped[datetime | None] = mapped_column(TZ)
    last_error: Mapped[str | None] = mapped_column(String(200))
    runs: Mapped[int] = mapped_column(Integer, default=0)
