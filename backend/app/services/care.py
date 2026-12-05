"""Кабинет врача и раздел «Врач» у родственников.

Врач (или аккаунт поликлиники, или админ) работает с пациентом только после проверки, что семья
прикреплена к его поликлинике (clinic_patients); затем транзакция получает app.family_id
этого пациента (RLS). Назначенное лекарство становится задачами type='med' — их напоминает
бот и экран близкого, родные отмечают приём как обычно. Запись на приём — задача type='meeting'
за 2 часа до времени. Родным уходит сообщение в Telegram (или письмо).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError

from app import schemas_pro as p
from app.core.errors import AppError, ConflictError, NotFoundError
from app.db import models as m
from app.db.session import scope_family
from app.repositories import Repo
from app.repositories.care import CareRepo
from app.services import family as family_service
from app.services import mapping, notify, tokens, uploads
from app.services import tasks as task_service
from app.services.context import Ctx, FamilyCtx, ProCtx
from app.services.schedule import local_date, week_stats
from app.services.staff import ConsentRequiredError, _audit
from app.services.views import phone_status

REMIND_BEFORE = timedelta(hours=2)
EARLIEST_REMINDER = time(7, 0)

TEXTS = {
    "rx": {"ru": "🩺 {doctor} назначил(а) {name}: {drug} {dose}, в {times}.{days}{buy}\nНапоминания уже в расписании.",
           "kk": "🩺 {doctor} {name} үшін дәрі тағайындады: {drug} {dose}, сағат {times}.{days}{buy}\n"
                 "Еске салулар кестеге қосылды."},
    "rx_days": {"ru": " Курс: {n} дн.", "kk": " Курс: {n} күн."},
    "rx_buy": {"ru": "\n🛒 Нужно купить.", "kk": "\n🛒 Сатып алу керек."},
    "rx_stop": {"ru": "🩺 Врач отменил лекарство: {drug}. Напоминаний больше не будет.",
                "kk": "🩺 Дәрігер дәріні тоқтатты: {drug}. Енді еске салынбайды."},
    "appt": {"ru": "📅 {kind}: {title}\n{when}{place}\nНапомним за 2 часа.",
             "kk": "📅 {kind}: {title}\n{when}{place}\n2 сағат бұрын еске саламыз."},
    "appt_moved": {"ru": "📅 Изменение записи: {title}\n{when}{place}",
                   "kk": "📅 Жазылу өзгерді: {title}\n{when}{place}"},
    "appt_cancel": {"ru": "📅 Запись отменена: {title}, {when}", "kk": "📅 Жазылу тоқтатылды: {title}, {when}"},
    "file": {"ru": "📄 Новый документ в медкарте: {title}. Откройте раздел «Врач».",
             "kk": "📄 Медкартада жаңа құжат: {title}. «Дәрігер» бөлімін ашыңыз."},
    "attached": {"ru": "🏥 {name} прикреплён(а) к поликлинике «{clinic}». Назначения врача будут в разделе «Врач».",
                 "kk": "🏥 {name} «{clinic}» емханасына тіркелді. Дәрігер тағайындаулары «Дәрігер» бөлімінде."},
}
KIND = {"visit": {"ru": "Приём", "kk": "Қабылдау"}, "referral": {"ru": "Направление", "kk": "Жолдама"},
        "test": {"ru": "Обследование", "kk": "Тексеру"}}


def _lang(r: m.Relative) -> str:
    return "kk" if r.language == "kk" else "ru"


async def tell_family(repo: Repo, f: m.Family, key: str, build: Any) -> None:
    """Сообщение каждому родственнику на его языке: build(lang) -> текст."""
    for r in f.relatives:
        await notify.to_relative(repo, family_id=f.id, relative_id=r.id, telegram_id=r.telegram_id, email=r.email,
                                 key=f"care:{key}:{r.id}", kind="care", text=build(_lang(r)))


def family_ctx(ctx: Ctx, f: m.Family) -> FamilyCtx:
    return FamilyCtx(session=ctx.session, settings=ctx.settings, media=ctx.media, now=ctx.now, family=f)


# ---------------------------------------------------------------- доступ к пациенту

async def _clinic_for(ctx: ProCtx, clinic_id: int | None) -> m.Clinic:
    """Поликлиника для действия: своя у врача, у админа — из запроса."""
    cid = clinic_id if ctx.is_admin else ctx.staff.clinic_id
    c = await CareRepo(ctx.session).clinic(cid or 0)
    if c is None:
        raise AppError("Укажите поликлинику", code="clinic_required") if ctx.is_admin and cid is None \
            else NotFoundError("Поликлиника не найдена", code="clinic_not_found")
    return c


async def open_patient(ctx: ProCtx, family_id: int) -> tuple[FamilyCtx, m.ClinicPatient]:
    """Пациент своей поликлиники (админ — любой). Чужой — 404. Дальше RLS видит только эту семью."""
    care = CareRepo(ctx.session)
    if ctx.is_admin:
        links = await care.patient_links(family_id)
        link = links[0] if links else None
    else:
        link = await care.clinic_patient(ctx.staff.clinic_id or 0, family_id)
    if link is None:
        raise NotFoundError("Пациент не найден", code="patient_not_found")
    await scope_family(ctx.session, family_id)
    f = await ctx.repo.family(family_id)
    if f is None:
        raise NotFoundError("Пациент не найден", code="patient_not_found")
    await _audit(ctx, "patient.open", ctx.staff, family_id=family_id)
    return family_ctx(ctx, f), link


async def _doctor_id(ctx: ProCtx, clinic_id: int, doctor_id: int | None) -> int | None:
    if ctx.role == "doctor" and doctor_id is None:
        return ctx.staff.id
    if doctor_id is None:
        return None
    d = await CareRepo(ctx.session).staff(doctor_id)
    if d is None or d.clinic_id != clinic_id or d.role not in ("doctor", "clinic"):
        raise NotFoundError("Врач не найден", code="doctor_not_found")
    return d.id


async def _brief(ctx: Ctx, rows: list[m.ClinicPatient]) -> list[p.PatientBrief]:
    care = CareRepo(ctx.session)
    ids = {r.family_id for r in rows}
    fams = await care.families(ids)
    cards = await care.cards(ids)
    missed = await care.missed_since(ids, ctx.now - timedelta(days=7))
    nxt = await care.next_appointments(ids, ctx.now)
    people = await care.staff_names({r.doctor_id for r in rows if r.doctor_id})
    clinics = {c.id: c.name for c in await care.clinics()}
    out = []
    for r in rows:
        f = fams.get(r.family_id)
        if f is None:
            continue
        c = cards.get(r.family_id)
        doc = people.get(r.doctor_id or 0)
        out.append(p.PatientBrief(
            family_id=f.id, elder_name=f.elder_name, birth_year=c.birth_year if c else None,
            diagnosis=c.diagnosis if c else "", doctor_id=r.doctor_id, doctor_name=doc.name if doc else None,
            clinic_id=r.clinic_id, clinic_name=clinics.get(r.clinic_id, ""),
            phone_status=phone_status(f, ctx.now),  # type: ignore[arg-type]
            missed_week=missed.get(f.id, 0), next_appointment=nxt.get(f.id), created_at=r.created_at))
    return out


async def list_patients(ctx: ProCtx, *, mine: bool, clinic_id: int | None) -> list[p.PatientBrief]:
    care = CareRepo(ctx.session)
    cid = clinic_id if ctx.is_admin else ctx.staff.clinic_id
    rows = await care.clinic_patients(cid, doctor_id=ctx.staff.id if mine and ctx.role == "doctor" else None)
    # Имя, медкарта и пропуски читаются под политикой clinic_read (только прикреплённые пациенты).
    return await _brief(ctx, rows)


async def create_patient(ctx: ProCtx, body: p.NewPatientIn) -> p.NewPatientOut:
    """Новый пациент: семья с первым родственником + медкарта. Код семьи врач передаёт родным."""
    if not body.consent:
        raise ConsentRequiredError("Подтвердите согласие пациента или его представителя")
    clinic = await _clinic_for(ctx, body.clinic_id)
    doctor_id = await _doctor_id(ctx, clinic.id, body.doctor_id)
    elder_token = tokens.new_elder_token()
    f = m.Family(code=await family_service._unique_code(ctx), elder_token_hash=tokens.hash_token(elder_token),
                 elder_token_enc=elder_token, elder_name=body.elder_name, language=body.language, tz=body.tz,
                 notes="", consent_at=ctx.now, demo_miss_seconds=ctx.settings.demo_miss_seconds,
                 miss_minutes_urgent=15, miss_minutes_normal=30, offline_minutes=5, demo_mode=False,
                 phone_alerted=False)
    f.relatives = [m.Relative(name=body.relative_name, relation=body.relation, telegram_id=None, language="ru",
                              notify_order=1, phone=body.relative_phone)]
    # Новая семья ещё не видна под app.clinic_id: вставка идёт в её собственном app.family_id.
    ctx.session.add(f)
    await _insert_family(ctx, f)
    ctx.session.add(m.PatientCard(family_id=f.id, birth_year=body.birth_year, diagnosis=body.diagnosis, stage="",
                                  allergies="", chronic="", notes="", blood_type="", updated_by=ctx.staff.id))
    link = m.ClinicPatient(clinic_id=clinic.id, family_id=f.id, doctor_id=doctor_id, status="active")
    ctx.session.add(link)
    await ctx.session.flush()
    await _audit(ctx, "patient.create", ctx.staff, family_id=f.id, target_type="clinic", target_id=clinic.id,
                 consent=True)
    brief = (await _brief(ctx, [link]))[0]
    return p.NewPatientOut(patient=brief, family_code=f.code)


async def _insert_family(ctx: ProCtx, f: m.Family) -> None:
    """id семьи нужен до app.family_id: берём его из последовательности, потом вставляем под RLS."""
    from sqlalchemy import text

    f.id = int((await ctx.session.execute(text("SELECT nextval('families_id_seq')"))).scalar_one())
    await scope_family(ctx.session, f.id)
    await ctx.session.flush()


async def attach_patient(ctx: ProCtx, body: p.AttachPatientIn) -> p.NewPatientOut:
    """Семья уже в Umutpa: родные назвали врачу код семьи — это и есть их согласие."""
    from app.db.session import scope_clinic, scope_system

    clinic = await _clinic_for(ctx, body.clinic_id)
    doctor_id = await _doctor_id(ctx, clinic.id, body.doctor_id)
    norm = tokens.normalize_family_code(body.code)
    # Поиск по коду — по всем семьям (как вход по коду), затем возвращаемся в контекст поликлиники.
    await scope_system(ctx.session)
    f = await ctx.repo.family_by_code(norm) if norm else None
    from sqlalchemy import text

    if not ctx.is_admin:
        await ctx.session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
        await scope_clinic(ctx.session, clinic.id)
    if f is None:
        raise NotFoundError("Код не найден", code="code_not_found")
    await scope_family(ctx.session, f.id)
    care = CareRepo(ctx.session)
    link = await care.any_clinic_patient(clinic.id, f.id)
    if link is not None and link.status == "active":
        raise ConflictError("Пациент уже прикреплён к поликлинике", code="already_attached")
    if link is None:
        link = m.ClinicPatient(clinic_id=clinic.id, family_id=f.id, doctor_id=doctor_id, status="active")
        ctx.session.add(link)
    else:
        link.status, link.doctor_id = "active", doctor_id
    if await care.card(f.id) is None:
        ctx.session.add(m.PatientCard(family_id=f.id, diagnosis="", stage="", allergies="", chronic="", notes="",
                                      blood_type="", updated_by=ctx.staff.id))
    try:
        async with ctx.session.begin_nested():
            await ctx.session.flush()
    except IntegrityError as exc:
        raise ConflictError("Пациент уже прикреплён к поликлинике", code="already_attached") from exc
    await tell_family(ctx.repo, f, f"attach:{link.id}",
                      lambda lang: TEXTS["attached"][lang].format(name=f.elder_name, clinic=clinic.name))
    await _audit(ctx, "patient.attach", ctx.staff, family_id=f.id, target_type="clinic", target_id=clinic.id)
    return p.NewPatientOut(patient=(await _brief(ctx, [link]))[0], family_code=f.code)


async def detach_patient(ctx: ProCtx, family_id: int) -> None:
    _, link = await open_patient(ctx, family_id)
    link.status = "closed"
    await _audit(ctx, "patient.detach", ctx.staff, family_id=family_id, target_type="clinic", target_id=link.clinic_id)


async def set_doctor(ctx: ProCtx, family_id: int, doctor_id: int | None) -> p.PatientBrief:
    _, link = await open_patient(ctx, family_id)
    link.doctor_id = await _doctor_id(ctx, link.clinic_id, doctor_id) if doctor_id else None
    await _audit(ctx, "patient.doctor", ctx.staff, family_id=family_id, target_type="staff", target_id=link.doctor_id)
    return (await _brief(ctx, [link]))[0]


# ---------------------------------------------------------------- карточка пациента

async def card_view(care: CareRepo, family_id: int) -> p.CardOut | None:
    c = await care.card(family_id)
    if c is None:
        return None
    who = await care.staff(c.updated_by) if c.updated_by else None
    return p.CardOut(birth_year=c.birth_year, diagnosis=c.diagnosis or "", stage=c.stage or "",
                     allergies=c.allergies or "", chronic=c.chronic or "", notes=c.notes or "",
                     blood_type=c.blood_type or "", updated_at=c.updated_at, updated_by_name=who.name if who else None)


async def rx_views(fctx: FamilyCtx, rows: list[m.Prescription]) -> list[p.PrescriptionOut]:
    care = CareRepo(fctx.session)
    since = fctx.now - timedelta(days=7)
    task_ids = [t for r in rows for t in (r.task_ids or [])]
    counts = await care.event_counts(fctx.family.id, task_ids, since)
    people = await care.staff_names({r.doctor_id for r in rows if r.doctor_id})
    out = []
    for r in rows:
        taken = sum(counts.get(t, {}).get("done", 0) for t in r.task_ids or [])
        missed = sum(counts.get(t, {}).get("missed", 0) for t in r.task_ids or [])
        doc = people.get(r.doctor_id or 0)
        out.append(p.PrescriptionOut(
            id=r.id, drug=r.drug, dose=r.dose or "", times=list(r.times or []), instructions=r.instructions or "",
            start_date=r.start_date, end_date=r.end_date, to_buy=r.to_buy, bought_at=r.bought_at,
            bought_by=r.bought_by, active=r.active, doctor_name=doc.name if doc else None,
            task_ids=list(r.task_ids or []), taken_week=taken, missed_week=missed, created_at=r.created_at))
    return out


async def file_views(ctx: Ctx, rows: list[m.MedFile]) -> list[p.MedFileOut]:
    care = CareRepo(ctx.session)
    people = await care.staff_names({r.doctor_id for r in rows if r.doctor_id})
    out = []
    for r in rows:
        author = people[r.doctor_id].name if r.doctor_id in people else None
        out.append(p.MedFileOut(id=r.id, kind=r.kind, title=r.title or "",  # type: ignore[arg-type]
                                url=await ctx.media.url(r.file_key), mime=r.mime, author=author,
                                created_at=r.created_at))
    return out


async def appt_views(ctx: Ctx, rows: list[m.Appointment], *, with_names: bool = False) -> list[p.AppointmentOut]:
    care = CareRepo(ctx.session)
    people = await care.staff_names({r.doctor_id for r in rows if r.doctor_id})
    clinics = {c.id: c.name for c in await care.clinics()}
    fams = await care.families({r.family_id for r in rows}) if with_names else {}
    return [p.AppointmentOut(
        id=r.id, kind=r.kind, title=r.title, place=r.place or "", at=r.at, notes=r.notes or "",  # type: ignore[arg-type]
        status=r.status, doctor_name=people[r.doctor_id].name if r.doctor_id in people else None,  # type: ignore[arg-type]
        clinic_name=clinics.get(r.clinic_id or 0), family_id=r.family_id,
        elder_name=fams[r.family_id].elder_name if r.family_id in fams else None) for r in rows]


async def patient(ctx: ProCtx, family_id: int) -> p.PatientOut:
    fctx, link = await open_patient(ctx, family_id)
    f = fctx.family
    care = CareRepo(ctx.session)
    _, _, bars = await week_stats(fctx)
    return p.PatientOut(
        patient=(await _brief(ctx, [link]))[0],
        card=await card_view(care, f.id) or p.CardOut(),
        relatives=[p.RelativeBrief(id=r.id, name=r.name, relation=r.relation, phone=r.phone,
                                   telegram_linked=r.telegram_id is not None) for r in f.relatives],
        family_code=f.code,
        adherence=[p.AdherenceDay(date=d, done=done, missed=missed) for d, done, missed in bars],
        prescriptions=await rx_views(fctx, await care.prescriptions(f.id)),
        appointments=await appt_views(ctx, await care.appointments(f.id)),
        files=await file_views(ctx, await care.files(f.id)),
    )


async def save_card(ctx: ProCtx, family_id: int, body: p.CardIn) -> p.CardOut:
    fctx, _ = await open_patient(ctx, family_id)
    care = CareRepo(ctx.session)
    c = await care.card(family_id)
    if c is None:
        c = m.PatientCard(family_id=family_id)
        ctx.session.add(c)
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    c.updated_by = ctx.staff.id
    await ctx.session.flush()
    await ctx.session.refresh(c)
    await _audit(ctx, "card.update", ctx.staff, family_id=family_id)
    return await card_view(care, fctx.family.id) or p.CardOut()


# ---------------------------------------------------------------- назначения лекарств

def _hm(v: str) -> time:
    h, mi = v.split(":")
    return time(int(h), int(mi))


async def create_prescription(ctx: ProCtx, family_id: int, body: p.PrescriptionIn) -> p.PrescriptionOut:
    fctx, link = await open_patient(ctx, family_id)
    f = fctx.family
    today = local_date(f, ctx.now)
    start = body.start_date or today
    if start < today:
        start = today
    end = start + timedelta(days=body.days - 1) if body.days else None
    title = f"{body.drug} {body.dose}".strip()[:60]
    hint = (body.instructions or "")[:120]
    task_ids: list[int] = []
    for hhmm in body.times:
        repeat: dict[str, Any] = {"type": "once", "date": start.isoformat()} if body.days == 1 else {"type": "daily"}
        t = m.Task(family_id=f.id, type="med", icon="pill", title=title, hint=hint, photo_key=None, time=_hm(hhmm),
                   repeat=repeat, urgent=body.urgent, active=start <= today, phrase="", repeat_phrase="")
        ctx.session.add(t)
        await ctx.session.flush()
        await task_service.voice(fctx, t, keep_phrase=False)
        task_ids.append(t.id)
    rx = m.Prescription(family_id=f.id, clinic_id=link.clinic_id, doctor_id=ctx.staff.id if ctx.role != "admin"
                        else link.doctor_id, drug=body.drug, dose=body.dose, times=body.times,
                        instructions=body.instructions, start_date=start, end_date=end, to_buy=body.to_buy,
                        active=True, task_ids=task_ids)
    ctx.session.add(rx)
    await ctx.session.flush()
    await ctx.session.refresh(rx)
    days = body.days

    def text(lang: str) -> str:
        return TEXTS["rx"][lang].format(
            doctor=ctx.staff.name, name=f.elder_name, drug=body.drug, dose=body.dose, times=", ".join(body.times),
            days=TEXTS["rx_days"][lang].format(n=days) if days else "",
            buy=TEXTS["rx_buy"][lang] if body.to_buy else "")

    await tell_family(ctx.repo, f, f"rx:{rx.id}", text)
    await _audit(ctx, "prescription.create", ctx.staff, family_id=f.id, target_type="prescription", target_id=rx.id)
    return (await rx_views(fctx, [rx]))[0]


async def _rx_for_staff(ctx: ProCtx, rx_id: int) -> tuple[FamilyCtx, m.Prescription]:
    care = CareRepo(ctx.session)
    rx = await care.prescription_any(rx_id)  # под app.clinic_id видны только назначения своей поликлиники
    if rx is None:
        raise NotFoundError("Назначение не найдено")
    fctx, _ = await open_patient(ctx, rx.family_id)
    return fctx, rx


async def _stop_tasks(fctx: FamilyCtx, rx: m.Prescription) -> None:
    for tid in rx.task_ids or []:
        t = await fctx.repo.task(rx.family_id, tid)
        if t is not None:
            t.active = False


async def patch_prescription(ctx: ProCtx, rx_id: int, body: p.PrescriptionPatchIn) -> p.PrescriptionOut:
    fctx, rx = await _rx_for_staff(ctx, rx_id)
    if body.to_buy is not None:
        rx.to_buy = body.to_buy
        if body.to_buy:
            rx.bought_at = rx.bought_by = None
    if body.active is False and rx.active:
        rx.active = False
        if rx.end_date is None or rx.end_date >= local_date(fctx.family, ctx.now):
            rx.end_date = local_date(fctx.family, ctx.now)
        await _stop_tasks(fctx, rx)
        await tell_family(ctx.repo, fctx.family, f"rx-stop:{rx.id}",
                          lambda lang: TEXTS["rx_stop"][lang].format(drug=rx.drug))
    await _audit(ctx, "prescription.update", ctx.staff, family_id=rx.family_id, target_type="prescription",
                 target_id=rx.id, fields=sorted(body.model_dump(exclude_unset=True)))
    return (await rx_views(fctx, [rx]))[0]


async def sync_prescriptions(repo: Repo, f: m.Family, now: datetime) -> None:
    """Планировщик: курс начался — включить задачи, курс закончился — выключить."""
    care = CareRepo(repo.s)
    today = local_date(f, now)
    for rx in await care.expired_prescriptions(f.id, today):
        rx.active = False
        for tid in rx.task_ids or []:
            t = await repo.task(f.id, tid)
            if t is not None:
                t.active = False
    for rx in await care.prescriptions(f.id, active_only=True):
        if rx.start_date <= today and (rx.end_date is None or rx.end_date >= today):
            for tid in rx.task_ids or []:
                t = await repo.task(f.id, tid)
                if t is not None and not t.active and rx.start_date == today and t.created_at.date() < today:
                    t.active = True


# ---------------------------------------------------------------- анализы и документы

async def _store_file(ctx: Ctx, family_id: int, file: UploadFile) -> tuple[str, str]:
    data = await file.read(ctx.settings.max_upload_bytes + 1)
    found = uploads.validate(data, kind=uploads.Kind.document, max_bytes=ctx.settings.max_upload_bytes)
    key = await ctx.media.put(family_id, "med", data, found.mime, found.ext)
    return key, found.mime


async def upload_file(ctx: ProCtx, family_id: int, file: UploadFile, kind: str, title: str) -> p.MedFileOut:
    fctx, _ = await open_patient(ctx, family_id)
    key, mime = await _store_file(ctx, family_id, file)
    row = m.MedFile(family_id=family_id, doctor_id=ctx.staff.id if ctx.role != "admin" else None, kind=kind,
                    title=title, file_key=key, mime=mime)
    ctx.session.add(row)
    await ctx.session.flush()
    await ctx.session.refresh(row)
    await tell_family(ctx.repo, fctx.family, f"file:{row.id}", lambda lang: TEXTS["file"][lang].format(title=title))
    await _audit(ctx, "medfile.create", ctx.staff, family_id=family_id, target_type="med_file", target_id=row.id)
    return (await file_views(ctx, [row]))[0]


async def delete_file(ctx: ProCtx, file_id: int) -> None:
    row = await CareRepo(ctx.session).file_any(file_id)
    if row is None:
        raise NotFoundError("Документ не найден")
    await open_patient(ctx, row.family_id)
    await ctx.session.delete(row)
    await ctx.media.delete(row.file_key)
    await _audit(ctx, "medfile.delete", ctx.staff, family_id=row.family_id, target_type="med_file", target_id=file_id)


# ---------------------------------------------------------------- записи и направления

def _when(f: m.Family, at: datetime) -> str:
    local = at.astimezone(mapping.family(f).zone)
    return local.strftime("%d.%m.%Y %H:%M")


def _reminder(f: m.Family, at: datetime) -> tuple[date, time]:
    zone = mapping.family(f).zone
    local = at.astimezone(zone)
    remind = local - REMIND_BEFORE
    if remind.date() != local.date() or remind.time() < EARLIEST_REMINDER:
        remind = local.replace(hour=EARLIEST_REMINDER.hour, minute=0) if local.time() > EARLIEST_REMINDER else local
    return remind.date(), remind.time().replace(second=0, microsecond=0)


async def _reminder_task(fctx: FamilyCtx, a: m.Appointment) -> None:
    f = fctx.family
    d, tm = _reminder(f, a.at)
    title = a.title[:60]
    hint = f"{a.at.astimezone(mapping.family(f).zone).strftime('%H:%M')} {a.place}".strip()[:120]
    if a.task_id is not None:
        t = await fctx.repo.task(f.id, a.task_id)
        if t is not None:
            t.time, t.repeat, t.hint, t.active = tm, {"type": "once", "date": d.isoformat()}, hint, True
            await task_service.voice(fctx, t, keep_phrase=False)
            return
    t = m.Task(family_id=f.id, type="meeting", icon="doctor", title=title, hint=hint, photo_key=None, time=tm,
               repeat={"type": "once", "date": d.isoformat()}, urgent=True, active=True, phrase="", repeat_phrase="")
    fctx.session.add(t)
    await fctx.session.flush()
    await task_service.voice(fctx, t, keep_phrase=False)
    a.task_id = t.id


async def create_appointment(ctx: ProCtx, family_id: int, body: p.AppointmentIn) -> p.AppointmentOut:
    fctx, link = await open_patient(ctx, family_id)
    f = fctx.family
    if body.at < ctx.now - timedelta(minutes=5):
        raise AppError("Время записи уже прошло", code="appointment_in_past")
    a = m.Appointment(family_id=f.id, clinic_id=link.clinic_id, doctor_id=ctx.staff.id if ctx.role != "admin"
                      else link.doctor_id, kind=body.kind, title=body.title, place=body.place, at=body.at,
                      notes=body.notes, status="planned")
    ctx.session.add(a)
    await ctx.session.flush()
    if body.remind:
        await _reminder_task(fctx, a)
    await ctx.session.flush()
    await ctx.session.refresh(a)
    place = f"\n📍 {body.place}" if body.place else ""
    await tell_family(ctx.repo, f, f"appt:{a.id}", lambda lang: TEXTS["appt"][lang].format(
        kind=KIND[body.kind][lang], title=body.title, when=_when(f, body.at), place=place))
    await _audit(ctx, "appointment.create", ctx.staff, family_id=f.id, target_type="appointment", target_id=a.id)
    return (await appt_views(ctx, [a]))[0]


async def patch_appointment(ctx: ProCtx, appt_id: int, body: p.AppointmentPatchIn) -> p.AppointmentOut:
    a = await CareRepo(ctx.session).appointment_any(appt_id)
    if a is None:
        raise NotFoundError("Запись не найдена")
    fctx, _ = await open_patient(ctx, a.family_id)
    f = fctx.family
    moved = body.at is not None and body.at != a.at
    for k in ("place", "notes"):
        v = getattr(body, k)
        if v is not None:
            setattr(a, k, v)
    if moved and body.at is not None:
        a.at = body.at
        if a.task_id is not None:
            await _reminder_task(fctx, a)
        await tell_family(ctx.repo, f, f"appt-move:{a.id}:{int(body.at.timestamp())}",
                          lambda lang: TEXTS["appt_moved"][lang].format(
                              title=a.title, when=_when(f, a.at), place=f"\n📍 {a.place}" if a.place else ""))
    if body.status is not None and body.status != a.status:
        a.status = body.status
        if body.status != "planned" and a.task_id is not None:
            t = await fctx.repo.task(f.id, a.task_id)
            if t is not None and body.status == "canceled":
                t.active = False
        if body.status == "canceled":
            await tell_family(ctx.repo, f, f"appt-cancel:{a.id}",
                              lambda lang: TEXTS["appt_cancel"][lang].format(title=a.title, when=_when(f, a.at)))
    await ctx.session.flush()
    await ctx.session.refresh(a)
    await _audit(ctx, "appointment.update", ctx.staff, family_id=f.id, target_type="appointment", target_id=a.id)
    return (await appt_views(ctx, [a]))[0]


async def clinic_agenda(ctx: ProCtx, days: int, clinic_id: int | None) -> list[p.AppointmentOut]:
    """Записи поликлиники на ближайшие дни (для регистратуры и врача)."""
    cid = clinic_id if ctx.is_admin else ctx.staff.clinic_id
    start = ctx.now - timedelta(hours=12)
    rows = await CareRepo(ctx.session).clinic_appointments(cid, start, start + timedelta(days=days))
    return await appt_views(ctx, rows, with_names=True)


# ---------------------------------------------------------------- раздел «Врач» у родственников

async def family_view(ctx: FamilyCtx) -> p.CareOut:
    care = CareRepo(ctx.session)
    f = ctx.family
    links = await care.patient_links(f.id)
    clinics = {c.id: c for c in await care.clinics()}
    doctors = [x for x in await care.staff_list() if x.role in ("doctor",) and x.status == "active"
               and x.clinic_id in {lk.clinic_id for lk in links}]
    rx = await rx_views(ctx, await care.prescriptions(f.id))
    return p.CareOut(
        clinics=[p.ClinicBrief(id=c.id, name=c.name, city=c.city or "", district=c.district or "")
                 for lk in links if (c := clinics.get(lk.clinic_id))],
        doctors=[p.DoctorBrief(id=d.id, name=d.name, specialty=d.specialty or "",
                               clinic_name=clinics[d.clinic_id].name if d.clinic_id in clinics else "")
                 for d in doctors],
        card=await card_view(care, f.id),
        prescriptions=rx,
        to_buy=[r for r in rx if r.active and r.to_buy and r.bought_at is None],
        appointments=await appt_views(ctx, await care.appointments(f.id)),
        files=await file_views(ctx, await care.files(f.id)),
    )


async def mark_bought(ctx: FamilyCtx, rx_id: int) -> p.PrescriptionOut:
    rx = await CareRepo(ctx.session).prescription(ctx.family.id, rx_id)
    if rx is None:
        raise NotFoundError("Назначение не найдено")
    rx.bought_at, rx.bought_by = ctx.now, ctx.relative.name
    await ctx.repo.audit(action="prescription.bought", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="prescription", target_id=rx.id)
    return (await rx_views(ctx, [rx]))[0]


async def family_upload(ctx: FamilyCtx, file: UploadFile, kind: str, title: str) -> p.MedFileOut:
    """Родные тоже могут положить анализы: врач увидит их в карточке пациента."""
    key, mime = await _store_file(ctx, ctx.family.id, file)
    row = m.MedFile(family_id=ctx.family.id, relative_id=ctx.relative.id, kind=kind, title=title, file_key=key,
                    mime=mime)
    ctx.session.add(row)
    await ctx.session.flush()
    await ctx.session.refresh(row)
    await ctx.repo.audit(action="medfile.create", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="med_file", target_id=row.id)
    out = (await file_views(ctx, [row]))[0]
    out.author = ctx.relative.name
    return out


async def family_delete_file(ctx: FamilyCtx, file_id: int) -> None:
    row = await CareRepo(ctx.session).file(ctx.family.id, file_id)
    if row is None or row.relative_id is None:  # документы врача удаляет только врач
        raise NotFoundError("Документ не найден")
    await ctx.session.delete(row)
    await ctx.media.delete(row.file_key)
    await ctx.repo.audit(action="medfile.delete", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="med_file", target_id=file_id)
