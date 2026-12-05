"""Модели данных по разделу «Данные» ТЗ v4 + поля из docs/AI_BACKEND.md + служебные таблицы.

Время событий — timestamptz (UTC), время задачи — time в поясе семьи.
Чувствительные поля шифруются (EncryptedText), файлы хранятся ключами Storage (*_key).
У каждой таблицы с данными семьи есть family_id: по нему фильтруются запросы и RLS-политики.
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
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


# ================================================================ поликлиники, врачи, волонтёры
#
# Роли сотрудников: admin (вся система), clinic (аккаунт поликлиники: врачи, пациенты, волонтёры),
# doctor (пациенты своей поликлиники), volunteer (помощь семьям после проверки и согласия семьи).
# RLS: app.clinic_id и app.volunteer_id выставляются из токена сотрудника; данные пациента
# читаются только после проверки связи clinic_patients и app.family_id (см. миграцию 0013).


class Clinic(TimestampMixin, Base):
    __tablename__ = "clinics"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(60), default="")
    district: Mapped[str] = mapped_column(String(80), default="")
    address: Mapped[str] = mapped_column(EncryptedText, default="")
    phone: Mapped[str] = mapped_column(EncryptedText, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Staff(TimestampMixin, Base):
    __tablename__ = "staff"
    __table_args__ = (
        CheckConstraint("role IN ('admin','clinic','doctor','volunteer')", name="role"),
        CheckConstraint("status IN ('active','pending','blocked')", name="status"),
        Index("ix_staff_clinic_id", "clinic_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    role: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="active")
    clinic_id: Mapped[int | None] = mapped_column(ForeignKey("clinics.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(80))
    specialty: Mapped[str] = mapped_column(String(60), default="")
    login: Mapped[str | None] = mapped_column(String(60), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(200))
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    phone: Mapped[str] = mapped_column(EncryptedText, default="")
    district: Mapped[str] = mapped_column(String(80), default="")
    about: Mapped[str] = mapped_column(String(300), default="")
    verified_at: Mapped[datetime | None] = mapped_column(TZ)
    verified_by: Mapped[int | None] = mapped_column(BigInteger)
    last_login_at: Mapped[datetime | None] = mapped_column(TZ)


class ClinicPatient(Base):
    """Пациент (семья) прикреплён к поликлинике; doctor_id — лечащий врач."""

    __tablename__ = "clinic_patients"
    __table_args__ = (
        UniqueConstraint("clinic_id", "family_id", name="uq_clinic_patients"),
        Index("ix_clinic_patients_family_id", "family_id"),
        CheckConstraint("status IN ('active','closed')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id", ondelete="CASCADE"))
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(10), default="active")
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class PatientCard(TimestampMixin, Base):
    """Медкарта: одна на семью. Диагноз и заметки зашифрованы."""

    __tablename__ = "patient_cards"

    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"), primary_key=True)
    birth_year: Mapped[int | None] = mapped_column(SmallInteger)
    diagnosis: Mapped[str] = mapped_column(EncryptedText, default="")
    stage: Mapped[str] = mapped_column(String(20), default="")
    allergies: Mapped[str] = mapped_column(EncryptedText, default="")
    chronic: Mapped[str] = mapped_column(EncryptedText, default="")
    notes: Mapped[str] = mapped_column(EncryptedText, default="")
    blood_type: Mapped[str] = mapped_column(String(12), default="")
    updated_by: Mapped[int | None] = mapped_column(BigInteger)


class Prescription(TimestampMixin, Base):
    """Назначение лекарства. Каждое время приёма — задача type='med' (напоминание в боте и на экране)."""

    __tablename__ = "prescriptions"
    __table_args__ = (Index("ix_prescriptions_family_id", "family_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    clinic_id: Mapped[int | None] = mapped_column(ForeignKey("clinics.id", ondelete="SET NULL"))
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id", ondelete="SET NULL"))
    drug: Mapped[str] = mapped_column(String(80))
    dose: Mapped[str] = mapped_column(String(60), default="")
    times: Mapped[list[str]] = mapped_column(JSONB, default=list)
    instructions: Mapped[str] = mapped_column(EncryptedText, default="")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    to_buy: Mapped[bool] = mapped_column(Boolean, default=False)
    bought_at: Mapped[datetime | None] = mapped_column(TZ)
    bought_by: Mapped[str | None] = mapped_column(String(60))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    task_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger), default=list)


class MedFile(Base):
    """Анализы, заключения, направления: файл в Storage (фото или PDF)."""

    __tablename__ = "med_files"
    __table_args__ = (
        Index("ix_med_files_family_id", "family_id"),
        CheckConstraint("kind IN ('analysis','conclusion','referral','other')", name="kind"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id", ondelete="SET NULL"))
    relative_id: Mapped[int | None] = mapped_column(ForeignKey("relatives.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(12), default="analysis")
    title: Mapped[str] = mapped_column(EncryptedText, default="")
    file_key: Mapped[str] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class Appointment(TimestampMixin, Base):
    """Запись на приём или направление на обследование. Напоминание — задача type='meeting'."""

    __tablename__ = "appointments"
    __table_args__ = (
        Index("ix_appointments_family_at", "family_id", "at"),
        Index("ix_appointments_clinic_at", "clinic_id", "at"),
        CheckConstraint("kind IN ('visit','referral','test')", name="kind"),
        CheckConstraint("status IN ('planned','done','canceled','missed')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    clinic_id: Mapped[int | None] = mapped_column(ForeignKey("clinics.id", ondelete="SET NULL"))
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(10), default="visit")
    title: Mapped[str] = mapped_column(String(120))
    place: Mapped[str] = mapped_column(String(160), default="")
    at: Mapped[datetime] = mapped_column(TZ)
    notes: Mapped[str] = mapped_column(EncryptedText, default="")
    status: Mapped[str] = mapped_column(String(10), default="planned")
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"))


class HelpRequest(TimestampMixin, Base):
    """Просьба семьи о помощи волонтёра. Волонтёры видят только район, вид помощи и короткую заметку."""

    __tablename__ = "help_requests"
    __table_args__ = (
        Index("ix_help_requests_family_id", "family_id"),
        Index("ix_help_requests_open", "status", postgresql_where=text("status = 'open'")),
        CheckConstraint("status IN ('open','matched','closed')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    district: Mapped[str] = mapped_column(String(80))
    kinds: Mapped[list[str]] = mapped_column(JSONB, default=list)
    note: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(10), default="open")
    relative_id: Mapped[int | None] = mapped_column(ForeignKey("relatives.id", ondelete="SET NULL"))


class VolunteerLink(TimestampMixin, Base):
    """Волонтёр ↔ семья: requested (предложил помощь) → active (семья согласилась) → ended."""

    __tablename__ = "volunteer_links"
    __table_args__ = (
        Index("ix_volunteer_links_family_id", "family_id"),
        Index("ix_volunteer_links_volunteer_id", "volunteer_id"),
        Index("uq_volunteer_links_open", "family_id", "volunteer_id", unique=True,
              postgresql_where=text("status IN ('requested','active')")),
        CheckConstraint("status IN ('requested','active','declined','ended')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    volunteer_id: Mapped[int] = mapped_column(ForeignKey("staff.id", ondelete="CASCADE"))
    request_id: Mapped[int | None] = mapped_column(ForeignKey("help_requests.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(10), default="requested")
    message: Mapped[str] = mapped_column(String(300), default="")
    consent_at: Mapped[datetime | None] = mapped_column(TZ)
    consent_by: Mapped[int | None] = mapped_column(ForeignKey("relatives.id", ondelete="SET NULL"))
    ended_at: Mapped[datetime | None] = mapped_column(TZ)


class VolunteerVisit(Base):
    """Отметка волонтёра «помог сегодня». Семья подтверждает; без ответа 3 дня — засчитывается."""

    __tablename__ = "volunteer_visits"
    __table_args__ = (
        UniqueConstraint("link_id", "day", name="uq_volunteer_visits_day"),
        Index("ix_volunteer_visits_family_id", "family_id"),
        Index("ix_volunteer_visits_volunteer_id", "volunteer_id"),
        CheckConstraint("status IN ('pending','confirmed','rejected')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    link_id: Mapped[int] = mapped_column(ForeignKey("volunteer_links.id", ondelete="CASCADE"))
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    volunteer_id: Mapped[int] = mapped_column(ForeignKey("staff.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    note: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(10), default="pending")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("relatives.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class Certificate(Base):
    """Сертификат волонтёра за 30+ дней помощи. Публично проверяется по коду (QR), без данных семьи."""

    __tablename__ = "certificates"
    __table_args__ = (Index("ix_certificates_volunteer_id", "volunteer_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    volunteer_id: Mapped[int] = mapped_column(ForeignKey("staff.id", ondelete="CASCADE"))
    clinic_id: Mapped[int | None] = mapped_column(ForeignKey("clinics.id", ondelete="SET NULL"))
    volunteer_name: Mapped[str] = mapped_column(String(80))
    clinic_name: Mapped[str] = mapped_column(String(120), default="")
    days: Mapped[int] = mapped_column(SmallInteger)
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    issued_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
