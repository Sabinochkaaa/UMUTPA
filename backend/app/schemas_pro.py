"""Схемы API сотрудников (админ, поликлиника, врач, волонтёр) и раздела «Врач / Волонтёры» у родственников.

Входные схемы — extra="forbid" и ограничения длины, как в app.schemas.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator

from app.schemas import HHMM, PHONE, In, Lang, Out, _tz

Role = Literal["admin", "clinic", "doctor", "volunteer"]
StaffStatus = Literal["active", "pending", "blocked"]
FileKind = Literal["analysis", "conclusion", "referral", "other"]
ApptKind = Literal["visit", "referral", "test"]
ApptStatus = Literal["planned", "done", "canceled", "missed"]
HelpKind = Literal["walk", "shopping", "company", "meds", "call", "home"]
LinkStatus = Literal["requested", "active", "declined", "ended"]
VisitStatus = Literal["pending", "confirmed", "rejected"]

LOGIN = re.compile(r"^[a-z0-9][a-z0-9._-]{2,59}$")

Name = Annotated[str, Field(min_length=1, max_length=80)]
Login = Annotated[str, Field(min_length=3, max_length=60)]
Password = Annotated[str, Field(min_length=8, max_length=128)]
Phone = Annotated[str, Field(max_length=20)]


def _login(v: str | None) -> str | None:
    if v is None:
        return v
    v = v.strip().lower()
    if not LOGIN.match(v):
        raise ValueError("login: латиница, цифры, точка, дефис, 3–60 символов")
    return v


def _phone(v: str | None) -> str | None:
    if v and not PHONE.match(v):
        raise ValueError("invalid phone")
    return v


# ---------------------------------------------------------------- вход сотрудника

class StaffLoginIn(In):
    login: Login
    password: Annotated[str, Field(min_length=1, max_length=128)]

    _login = field_validator("login")(_login)


class StaffTelegramIn(In):
    init_data: Annotated[str, Field(min_length=10, max_length=8192)]


class PasswordChangeIn(In):
    old_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: Password


class VolunteerSignupIn(In):
    name: Name
    login: Login
    password: Password
    phone: Phone
    district: Annotated[str, Field(min_length=1, max_length=80)]
    clinic_id: int
    about: Annotated[str, Field(max_length=300)] = ""
    init_data: Annotated[str, Field(max_length=8192)] | None = None  # из Mini App: сразу привязать Telegram
    consent: bool = False  # согласие с правилами волонтёра

    _login = field_validator("login")(_login)
    _phone = field_validator("phone")(_phone)


class ClinicBrief(Out):
    id: int
    name: str
    city: str
    district: str


class StaffOut(Out):
    id: int
    role: Role
    status: StaffStatus
    clinic_id: int | None
    clinic_name: str | None = None
    name: str
    specialty: str
    login: str | None
    phone: str
    district: str
    about: str
    telegram_linked: bool
    verified_at: datetime | None
    last_login_at: datetime | None
    created_at: datetime


class StaffAuthOut(Out):
    token: str
    staff: StaffOut


class NewPasswordOut(Out):
    """Пароль показывается один раз: его передают сотруднику лично."""

    staff: StaffOut
    password: str


# ---------------------------------------------------------------- админ

class ClinicIn(In):
    name: Annotated[str, Field(min_length=2, max_length=120)]
    city: Annotated[str, Field(max_length=60)] = ""
    district: Annotated[str, Field(max_length=80)] = ""
    address: Annotated[str, Field(max_length=200)] = ""
    phone: Phone = ""
    # Аккаунт поликлиники создаётся сразу: логин выдаём, пароль показываем один раз
    login: Login | None = None
    account_name: Name | None = None

    _login = field_validator("login")(_login)
    _phone = field_validator("phone")(_phone)


class ClinicPatchIn(In):
    name: Annotated[str, Field(min_length=2, max_length=120)] | None = None
    city: Annotated[str, Field(max_length=60)] | None = None
    district: Annotated[str, Field(max_length=80)] | None = None
    address: Annotated[str, Field(max_length=200)] | None = None
    phone: Phone | None = None
    active: bool | None = None

    _phone = field_validator("phone")(_phone)


class ClinicOut(Out):
    id: int
    name: str
    city: str
    district: str
    address: str
    phone: str
    active: bool
    doctors: int = 0
    patients: int = 0
    volunteers: int = 0
    created_at: datetime


class NewClinicOut(Out):
    clinic: ClinicOut
    account: NewPasswordOut | None = None


class StaffIn(In):
    role: Role
    name: Name
    login: Login
    clinic_id: int | None = None
    specialty: Annotated[str, Field(max_length=60)] = ""
    phone: Phone = ""

    _login = field_validator("login")(_login)
    _phone = field_validator("phone")(_phone)


class StaffPatchIn(In):
    role: Role | None = None
    status: StaffStatus | None = None
    clinic_id: int | None = None
    name: Name | None = None
    specialty: Annotated[str, Field(max_length=60)] | None = None
    phone: Phone | None = None
    district: Annotated[str, Field(max_length=80)] | None = None

    _phone = field_validator("phone")(_phone)


class AdminStatsOut(Out):
    families: int
    clinics: int
    doctors: int
    patients: int
    volunteers_active: int
    volunteers_pending: int
    prescriptions_active: int
    appointments_upcoming: int
    help_requests_open: int
    certificates: int
    events_24h: dict[str, int]
    rls: bool


# ---------------------------------------------------------------- пациенты

class NewPatientIn(In):
    """Врач заводит пациента: создаётся семья с первым родственником, родные входят по коду семьи."""

    elder_name: Annotated[str, Field(min_length=1, max_length=80)]
    language: Lang = "kk"
    tz: Annotated[str, Field(max_length=64)] = "Asia/Almaty"
    birth_year: Annotated[int, Field(ge=1900, le=2100)] | None = None
    diagnosis: Annotated[str, Field(max_length=500)] = ""
    relative_name: Annotated[str, Field(min_length=1, max_length=60)]
    relation: Annotated[str, Field(max_length=40)] = ""
    relative_phone: Phone | None = None
    doctor_id: int | None = None
    clinic_id: int | None = None  # только для админа
    consent: bool = False  # врач подтверждает: согласие пациента или законного представителя получено

    _tz = field_validator("tz")(_tz)
    _phone = field_validator("relative_phone")(_phone)


class AttachPatientIn(In):
    """Прикрепить семью, которая уже пользуется Umutpa: родные называют врачу код семьи."""

    code: Annotated[str, Field(min_length=4, max_length=12)]
    doctor_id: int | None = None
    clinic_id: int | None = None


class PatientBrief(Out):
    family_id: int
    elder_name: str
    birth_year: int | None
    diagnosis: str
    doctor_id: int | None
    doctor_name: str | None
    clinic_id: int
    clinic_name: str
    phone_status: Literal["online", "offline", "never"]
    missed_week: int
    next_appointment: datetime | None
    created_at: datetime


class NewPatientOut(Out):
    patient: PatientBrief
    family_code: str


class CardIn(In):
    birth_year: Annotated[int, Field(ge=1900, le=2100)] | None = None
    diagnosis: Annotated[str, Field(max_length=500)] = ""
    stage: Annotated[str, Field(max_length=20)] = ""
    allergies: Annotated[str, Field(max_length=500)] = ""
    chronic: Annotated[str, Field(max_length=500)] = ""
    notes: Annotated[str, Field(max_length=2000)] = ""
    blood_type: Annotated[str, Field(max_length=12)] = ""


class CardOut(Out):
    birth_year: int | None = None
    diagnosis: str = ""
    stage: str = ""
    allergies: str = ""
    chronic: str = ""
    notes: str = ""
    blood_type: str = ""
    updated_at: datetime | None = None
    updated_by_name: str | None = None


class PrescriptionIn(In):
    drug: Annotated[str, Field(min_length=1, max_length=80)]
    dose: Annotated[str, Field(max_length=60)] = ""
    times: Annotated[list[str], Field(min_length=1, max_length=6)]
    days: Annotated[int, Field(ge=1, le=365)] | None = None  # None — постоянно
    start_date: date | None = None  # по умолчанию сегодня в поясе семьи
    instructions: Annotated[str, Field(max_length=300)] = ""
    to_buy: bool = False
    urgent: bool = True

    @field_validator("times")
    @classmethod
    def _times(cls, v: list[str]) -> list[str]:
        for t in v:
            if not HHMM.match(t):
                raise ValueError("time must be HH:MM")
        return sorted(set(v))


class PrescriptionPatchIn(In):
    active: bool | None = None
    to_buy: bool | None = None


class PrescriptionOut(Out):
    id: int
    drug: str
    dose: str
    times: list[str]
    instructions: str
    start_date: date
    end_date: date | None
    to_buy: bool
    bought_at: datetime | None
    bought_by: str | None
    active: bool
    doctor_name: str | None
    task_ids: list[int]
    taken_week: int = 0
    missed_week: int = 0
    created_at: datetime


class MedFileOut(Out):
    id: int
    kind: FileKind
    title: str
    url: str | None
    mime: str
    author: str | None
    created_at: datetime


class AppointmentIn(In):
    kind: ApptKind = "visit"
    title: Annotated[str, Field(min_length=1, max_length=120)]
    place: Annotated[str, Field(max_length=160)] = ""
    at: datetime
    notes: Annotated[str, Field(max_length=500)] = ""
    remind: bool = True  # напоминание близкому и родным за 2 часа

    @field_validator("at")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("at needs a time zone")
        return v


class AppointmentPatchIn(In):
    status: ApptStatus | None = None
    at: datetime | None = None
    place: Annotated[str, Field(max_length=160)] | None = None
    notes: Annotated[str, Field(max_length=500)] | None = None

    @field_validator("at")
    @classmethod
    def _aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("at needs a time zone")
        return v


class AppointmentOut(Out):
    id: int
    kind: ApptKind
    title: str
    place: str
    at: datetime
    notes: str
    status: ApptStatus
    doctor_name: str | None
    clinic_name: str | None
    family_id: int
    elder_name: str | None = None


class RelativeBrief(Out):
    id: int
    name: str
    relation: str
    phone: str | None
    telegram_linked: bool


class AdherenceDay(Out):
    date: date
    done: int
    missed: int


class PatientOut(Out):
    patient: PatientBrief
    card: CardOut
    relatives: list[RelativeBrief]
    family_code: str
    adherence: list[AdherenceDay]
    prescriptions: list[PrescriptionOut]
    appointments: list[AppointmentOut]
    files: list[MedFileOut]


# ---------------------------------------------------------------- раздел «Врач» у родственников

class DoctorBrief(Out):
    id: int
    name: str
    specialty: str
    clinic_name: str


class CareOut(Out):
    """Всё, что врач назначил, — для родных: медкарта, лекарства, что купить, записи, анализы."""

    clinics: list[ClinicBrief]
    doctors: list[DoctorBrief]
    card: CardOut | None
    prescriptions: list[PrescriptionOut]
    to_buy: list[PrescriptionOut]
    appointments: list[AppointmentOut]
    files: list[MedFileOut]


# ---------------------------------------------------------------- волонтёры

class HelpRequestIn(In):
    district: Annotated[str, Field(min_length=1, max_length=80)]
    kinds: Annotated[list[HelpKind], Field(min_length=1, max_length=6)]
    note: Annotated[str, Field(max_length=200)] = ""

    @field_validator("kinds")
    @classmethod
    def _uniq(cls, v: list[HelpKind]) -> list[HelpKind]:
        return list(dict.fromkeys(v))


class HelpRequestPatchIn(In):
    status: Literal["open", "closed"] | None = None
    district: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    kinds: Annotated[list[HelpKind], Field(min_length=1, max_length=6)] | None = None
    note: Annotated[str, Field(max_length=200)] | None = None


class HelpRequestOut(Out):
    """Для волонтёра — без имени, адреса и диагноза: только район, вид помощи и заметка семьи."""

    id: int
    district: str
    kinds: list[HelpKind]
    note: str
    status: Literal["open", "matched", "closed"]
    created_at: datetime
    offered: bool = False


class OfferIn(In):
    message: Annotated[str, Field(max_length=300)] = ""


class VolunteerPublic(Out):
    """Волонтёр глазами семьи. Телефон — только после согласия семьи."""

    id: int
    name: str
    district: str
    about: str
    verified: bool
    clinic_name: str | None
    phone: str | None = None
    confirmed_days: int = 0


class VisitOut(Out):
    id: int
    link_id: int
    day: date
    note: str
    status: VisitStatus
    counted: bool
    created_at: datetime


class FamilyLinkOut(Out):
    id: int
    status: LinkStatus
    message: str
    volunteer: VolunteerPublic
    request_id: int | None
    consent_at: datetime | None
    created_at: datetime
    visits: list[VisitOut] = Field(default_factory=list)


class FamilyVolunteersOut(Out):
    requests: list[HelpRequestOut]
    links: list[FamilyLinkOut]


class ElderForVolunteer(Out):
    """После согласия семьи: кому помогаем, где, как связаться с родными. Без медкарты."""

    elder_name: str
    home_address: str | None
    language: Lang
    relatives: list[RelativeBrief]
    today: list[dict[str, str]]


class VolunteerLinkOut(Out):
    id: int
    status: LinkStatus
    message: str
    request: HelpRequestOut | None
    elder: ElderForVolunteer | None
    visits: list[VisitOut]
    created_at: datetime


class VisitIn(In):
    note: Annotated[str, Field(max_length=300)] = ""


class ProgressOut(Out):
    confirmed_days: int
    pending_days: int
    goal: int
    can_issue: bool
    certificates: list[CertificateOut]


class RatingRow(Out):
    """Строка рейтинга: только публичное о волонтёре, без данных семей."""

    rank: int
    volunteer_id: int
    name: str
    district: str
    clinic_name: str
    days: int
    families: int
    certificates: int
    level: Literal["gold", "silver", "bronze", "starter"]


class RatingOut(Out):
    rows: list[RatingRow]
    volunteers: int
    total_days: int


class CertificateOut(Out):
    code: str
    volunteer_name: str
    clinic_name: str
    days: int
    period_start: date
    period_end: date
    issued_at: datetime
    valid: bool


class PublicClinicOut(Out):
    clinics: list[ClinicBrief]


class ReviewIn(In):
    action: Literal["confirm", "reject"]


class LinkActionIn(In):
    action: Literal["accept", "decline", "end"]


class VolunteerVerifyIn(In):
    action: Literal["approve", "block"]


class Ok(Out):
    ok: bool = True


ProgressOut.model_rebuild()
