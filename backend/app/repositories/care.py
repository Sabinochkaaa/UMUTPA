"""Доступ к таблицам поликлиник, сотрудников, медкарт и волонтёров.

Те же правила, что в app.repositories: только параметризованные запросы; данные пациента —
только с family_id; объект из URL ищется вместе с family_id, clinic_id или volunteer_id,
поэтому чужой объект даёт 404 (IDOR). RLS-политики из миграции 0013 — вторая линия защиты.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TypeVar

from sqlalchemy import Select, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models as m

T = TypeVar("T")


class CareRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def _all(self, q: Select[T]) -> list[T]:
        return list((await self.s.execute(q)).scalars())

    async def _one(self, q: Select[T]) -> T | None:
        return (await self.s.execute(q)).scalar_one_or_none()

    # ---------------------------------------------------------------- поликлиники

    async def clinic(self, clinic_id: int) -> m.Clinic | None:
        return await self._one(select(m.Clinic).where(m.Clinic.id == clinic_id))

    async def clinics(self, *, active_only: bool = False) -> list[m.Clinic]:
        q = select(m.Clinic).order_by(m.Clinic.name, m.Clinic.id)
        if active_only:
            q = q.where(m.Clinic.active.is_(True))
        return await self._all(q)

    async def clinic_counts(self) -> dict[int, dict[str, int]]:
        out: dict[int, dict[str, int]] = {}
        staff_rows = (await self.s.execute(
            select(m.Staff.clinic_id, m.Staff.role, func.count()).where(m.Staff.clinic_id.is_not(None))
            .where(m.Staff.status == "active").group_by(m.Staff.clinic_id, m.Staff.role))).all()
        for cid, role, n in staff_rows:
            out.setdefault(int(cid or 0), {})[f"{role}s"] = int(n)
        patient_rows = (await self.s.execute(
            select(m.ClinicPatient.clinic_id, func.count()).where(m.ClinicPatient.status == "active")
            .group_by(m.ClinicPatient.clinic_id))).all()
        for pcid, pn in patient_rows:
            out.setdefault(int(pcid), {})["patients"] = int(pn)
        return out

    # ---------------------------------------------------------------- сотрудники

    async def staff(self, staff_id: int) -> m.Staff | None:
        return await self._one(select(m.Staff).where(m.Staff.id == staff_id))

    async def staff_by_login(self, login: str) -> m.Staff | None:
        return await self._one(select(m.Staff).where(m.Staff.login == login))

    async def staff_by_telegram(self, telegram_id: int) -> m.Staff | None:
        return await self._one(select(m.Staff).where(m.Staff.telegram_id == telegram_id))

    async def login_taken(self, login: str) -> bool:
        return (await self.s.execute(select(m.Staff.id).where(m.Staff.login == login))).first() is not None

    async def staff_list(self, *, clinic_id: int | None = None, role: str | None = None,
                         status: str | None = None) -> list[m.Staff]:
        q = select(m.Staff).order_by(m.Staff.role, m.Staff.name, m.Staff.id)
        if clinic_id is not None:
            q = q.where(m.Staff.clinic_id == clinic_id)
        if role is not None:
            q = q.where(m.Staff.role == role)
        if status is not None:
            q = q.where(m.Staff.status == status)
        return await self._all(q)

    async def staff_names(self, ids: set[int]) -> dict[int, m.Staff]:
        if not ids:
            return {}
        return {x.id: x for x in await self._all(select(m.Staff).where(m.Staff.id.in_(ids)))}

    # ---------------------------------------------------------------- пациенты

    async def clinic_patient(self, clinic_id: int, family_id: int) -> m.ClinicPatient | None:
        q = select(m.ClinicPatient).where(m.ClinicPatient.clinic_id == clinic_id,
                                          m.ClinicPatient.family_id == family_id,
                                          m.ClinicPatient.status == "active")
        return await self._one(q)

    async def patient_links(self, family_id: int) -> list[m.ClinicPatient]:
        q = select(m.ClinicPatient).where(m.ClinicPatient.family_id == family_id,
                                          m.ClinicPatient.status == "active").order_by(m.ClinicPatient.id)
        return await self._all(q)

    async def clinic_patients(self, clinic_id: int | None, *, doctor_id: int | None = None) -> list[m.ClinicPatient]:
        q = select(m.ClinicPatient).where(m.ClinicPatient.status == "active").order_by(m.ClinicPatient.id.desc())
        if clinic_id is not None:
            q = q.where(m.ClinicPatient.clinic_id == clinic_id)
        if doctor_id is not None:
            q = q.where(m.ClinicPatient.doctor_id == doctor_id)
        return await self._all(q)

    async def any_clinic_patient(self, clinic_id: int, family_id: int) -> m.ClinicPatient | None:
        q = select(m.ClinicPatient).where(m.ClinicPatient.clinic_id == clinic_id,
                                          m.ClinicPatient.family_id == family_id)
        return await self._one(q)

    async def families(self, ids: set[int]) -> dict[int, m.Family]:
        if not ids:
            return {}
        return {f.id: f for f in await self._all(select(m.Family).where(m.Family.id.in_(ids)))}

    async def cards(self, ids: set[int]) -> dict[int, m.PatientCard]:
        if not ids:
            return {}
        return {c.family_id: c for c in await self._all(select(m.PatientCard).where(m.PatientCard.family_id.in_(ids)))}

    async def missed_since(self, ids: set[int], since: datetime) -> dict[int, int]:
        if not ids:
            return {}
        rows = (await self.s.execute(
            select(m.Event.family_id, func.count()).where(m.Event.family_id.in_(ids), m.Event.status == "missed",
                                                          m.Event.scheduled_at >= since)
            .group_by(m.Event.family_id))).all()
        return {int(f): int(n) for f, n in rows}

    async def next_appointments(self, ids: set[int], now: datetime) -> dict[int, datetime]:
        if not ids:
            return {}
        rows = (await self.s.execute(
            select(m.Appointment.family_id, func.min(m.Appointment.at))
            .where(m.Appointment.family_id.in_(ids), m.Appointment.status == "planned", m.Appointment.at >= now)
            .group_by(m.Appointment.family_id))).all()
        return {int(f): at for f, at in rows}

    # ---------------------------------------------------------------- медкарта и назначения

    async def card(self, family_id: int) -> m.PatientCard | None:
        return await self._one(select(m.PatientCard).where(m.PatientCard.family_id == family_id))

    async def prescriptions(self, family_id: int, *, active_only: bool = False) -> list[m.Prescription]:
        q = select(m.Prescription).where(m.Prescription.family_id == family_id)
        if active_only:
            q = q.where(m.Prescription.active.is_(True))
        return await self._all(q.order_by(m.Prescription.active.desc(), m.Prescription.id.desc()))

    async def prescription(self, family_id: int, rx_id: int) -> m.Prescription | None:
        q = select(m.Prescription).where(m.Prescription.id == rx_id, m.Prescription.family_id == family_id)
        return await self._one(q)

    async def prescription_any(self, rx_id: int) -> m.Prescription | None:
        """Для сотрудника: family_id узнаём из строки, доступ к пациенту проверяет сервис."""
        return await self._one(select(m.Prescription).where(m.Prescription.id == rx_id))

    async def expired_prescriptions(self, family_id: int, today: date) -> list[m.Prescription]:
        q = select(m.Prescription).where(m.Prescription.family_id == family_id, m.Prescription.active.is_(True),
                                         m.Prescription.end_date.is_not(None), m.Prescription.end_date < today)
        return await self._all(q)

    async def event_counts(self, family_id: int, task_ids: list[int], since: datetime) -> dict[int, dict[str, int]]:
        if not task_ids:
            return {}
        rows = (await self.s.execute(
            select(m.Event.task_id, m.Event.status, func.count())
            .where(m.Event.family_id == family_id, m.Event.task_id.in_(task_ids), m.Event.scheduled_at >= since)
            .group_by(m.Event.task_id, m.Event.status))).all()
        out: dict[int, dict[str, int]] = {}
        for tid, st, n in rows:
            out.setdefault(int(tid), {})[str(st)] = int(n)
        return out

    async def files(self, family_id: int) -> list[m.MedFile]:
        q = select(m.MedFile).where(m.MedFile.family_id == family_id).order_by(m.MedFile.id.desc())
        return await self._all(q)

    async def file(self, family_id: int, file_id: int) -> m.MedFile | None:
        return await self._one(select(m.MedFile).where(m.MedFile.id == file_id, m.MedFile.family_id == family_id))

    async def file_any(self, file_id: int) -> m.MedFile | None:
        return await self._one(select(m.MedFile).where(m.MedFile.id == file_id))

    async def appointments(self, family_id: int) -> list[m.Appointment]:
        q = select(m.Appointment).where(m.Appointment.family_id == family_id).order_by(m.Appointment.at.desc())
        return await self._all(q)

    async def appointment_any(self, appt_id: int) -> m.Appointment | None:
        return await self._one(select(m.Appointment).where(m.Appointment.id == appt_id))

    async def clinic_appointments(self, clinic_id: int | None, start: datetime, end: datetime) -> list[m.Appointment]:
        q = (select(m.Appointment).where(m.Appointment.at >= start, m.Appointment.at < end)
             .order_by(m.Appointment.at))
        if clinic_id is not None:
            q = q.where(m.Appointment.clinic_id == clinic_id)
        return await self._all(q)

    # ---------------------------------------------------------------- волонтёры

    async def help_requests(self, family_id: int) -> list[m.HelpRequest]:
        q = select(m.HelpRequest).where(m.HelpRequest.family_id == family_id).order_by(m.HelpRequest.id.desc())
        return await self._all(q)

    async def help_request(self, family_id: int, req_id: int) -> m.HelpRequest | None:
        q = select(m.HelpRequest).where(m.HelpRequest.id == req_id, m.HelpRequest.family_id == family_id)
        return await self._one(q)

    async def open_help_requests(self) -> list[m.HelpRequest]:
        q = select(m.HelpRequest).where(m.HelpRequest.status == "open").order_by(m.HelpRequest.id.desc()).limit(200)
        return await self._all(q)

    async def open_help_request(self, req_id: int) -> m.HelpRequest | None:
        q = select(m.HelpRequest).where(m.HelpRequest.id == req_id, m.HelpRequest.status == "open")
        return await self._one(q)

    async def help_requests_by_id(self, ids: set[int]) -> dict[int, m.HelpRequest]:
        if not ids:
            return {}
        return {r.id: r for r in await self._all(select(m.HelpRequest).where(m.HelpRequest.id.in_(ids)))}

    async def family_links(self, family_id: int) -> list[m.VolunteerLink]:
        q = select(m.VolunteerLink).where(m.VolunteerLink.family_id == family_id).order_by(m.VolunteerLink.id.desc())
        return await self._all(q)

    async def family_link(self, family_id: int, link_id: int) -> m.VolunteerLink | None:
        q = select(m.VolunteerLink).where(m.VolunteerLink.id == link_id, m.VolunteerLink.family_id == family_id)
        return await self._one(q)

    async def volunteer_links(self, volunteer_id: int) -> list[m.VolunteerLink]:
        q = (select(m.VolunteerLink).where(m.VolunteerLink.volunteer_id == volunteer_id)
             .order_by(m.VolunteerLink.id.desc()))
        return await self._all(q)

    async def volunteer_link(self, volunteer_id: int, link_id: int) -> m.VolunteerLink | None:
        q = select(m.VolunteerLink).where(m.VolunteerLink.id == link_id, m.VolunteerLink.volunteer_id == volunteer_id)
        return await self._one(q)

    async def open_link(self, family_id: int, volunteer_id: int) -> m.VolunteerLink | None:
        q = select(m.VolunteerLink).where(m.VolunteerLink.family_id == family_id,
                                          m.VolunteerLink.volunteer_id == volunteer_id,
                                          m.VolunteerLink.status.in_(("requested", "active")))
        return await self._one(q)

    async def visits_for_links(self, link_ids: list[int]) -> list[m.VolunteerVisit]:
        if not link_ids:
            return []
        q = (select(m.VolunteerVisit).where(m.VolunteerVisit.link_id.in_(link_ids))
             .order_by(m.VolunteerVisit.day.desc()))
        return await self._all(q)

    async def visit(self, family_id: int, visit_id: int) -> m.VolunteerVisit | None:
        q = select(m.VolunteerVisit).where(m.VolunteerVisit.id == visit_id, m.VolunteerVisit.family_id == family_id)
        return await self._one(q)

    async def visit_on(self, link_id: int, day: date) -> m.VolunteerVisit | None:
        q = select(m.VolunteerVisit).where(m.VolunteerVisit.link_id == link_id, m.VolunteerVisit.day == day)
        return await self._one(q)

    async def volunteer_visits(self, volunteer_id: int) -> list[m.VolunteerVisit]:
        q = (select(m.VolunteerVisit).where(m.VolunteerVisit.volunteer_id == volunteer_id)
             .order_by(m.VolunteerVisit.day))
        return await self._all(q)

    # --- рейтинг волонтёров (системный контекст)
    async def rating_volunteers(self) -> list[tuple[int, str, str, str | None]]:
        rows = await self.s.execute(
            select(m.Staff.id, m.Staff.name, m.Staff.district, m.Clinic.name)
            .outerjoin(m.Clinic, m.Clinic.id == m.Staff.clinic_id)
            .where(m.Staff.role == "volunteer", m.Staff.status == "active", m.Staff.verified_at.is_not(None)))
        return [(r[0], r[1], r[2], r[3]) for r in rows.all()]

    async def rating_visits(self, ids: list[int]) -> list[m.VolunteerVisit]:
        return await self._all(select(m.VolunteerVisit).where(
            m.VolunteerVisit.volunteer_id.in_(ids), m.VolunteerVisit.status != "rejected"))

    async def rating_certificates(self, ids: list[int]) -> dict[int, int]:
        rows = await self.s.execute(
            select(m.Certificate.volunteer_id, func.count()).where(
                m.Certificate.volunteer_id.in_(ids), m.Certificate.revoked.is_(False))
            .group_by(m.Certificate.volunteer_id))
        return {r[0]: int(r[1]) for r in rows.all()}

    async def certificates(self, volunteer_id: int) -> list[m.Certificate]:
        q = (select(m.Certificate).where(m.Certificate.volunteer_id == volunteer_id)
             .order_by(m.Certificate.id.desc()))
        return await self._all(q)

    async def certificate_by_code(self, code: str) -> m.Certificate | None:
        return await self._one(select(m.Certificate).where(m.Certificate.code == code))

    async def certificate_code_exists(self, code: str) -> bool:
        return (await self.s.execute(select(m.Certificate.id).where(m.Certificate.code == code))).first() is not None

    # ---------------------------------------------------------------- сводка админа

    async def admin_counts(self, now: datetime) -> dict[str, int]:
        queries = {
            "families": "SELECT count(*) FROM families",
            "clinics": "SELECT count(*) FROM clinics WHERE active",
            "doctors": "SELECT count(*) FROM staff WHERE role = 'doctor' AND status = 'active'",
            "patients": "SELECT count(DISTINCT family_id) FROM clinic_patients WHERE status = 'active'",
            "volunteers_active": "SELECT count(*) FROM staff WHERE role = 'volunteer' AND status = 'active'",
            "volunteers_pending": "SELECT count(*) FROM staff WHERE role = 'volunteer' AND status = 'pending'",
            "prescriptions_active": "SELECT count(*) FROM prescriptions WHERE active",
            "appointments_upcoming": "SELECT count(*) FROM appointments WHERE status = 'planned' AND at >= :now",
            "help_requests_open": "SELECT count(*) FROM help_requests WHERE status = 'open'",
            "certificates": "SELECT count(*) FROM certificates WHERE NOT revoked",
        }
        return {k: int((await self.s.execute(text(q), {"now": now})).scalar() or 0) for k, q in queries.items()}
