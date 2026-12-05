"""Волонтёры: просьбы семей о помощи, предложения волонтёров, согласие семьи, отметки визитов, сертификат.

Безопасность близкого (людей с деменцией легко обмануть):
- Волонтёр регистрируется сам, но предлагать помощь может только после проверки поликлиникой.
- В списке просьб волонтёр видит только район, вид помощи и заметку семьи — без имени, адреса, диагноза.
- Имя близкого, адрес и телефоны родных открываются только после согласия семьи (связь active).
  Медкарта волонтёру не открывается никогда. Семья может завершить связь в любой момент.
- Визит засчитывается, когда семья подтвердила его или не отклонила за 3 дня.
- Сертификат — за 30 засчитанных дней, от имени поликлиники, проверяется по QR без данных семьи.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.exc import IntegrityError

from app import schemas_pro as p
from app.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from app.db import models as m
from app.db.session import scope_family
from app.repositories.care import CareRepo
from app.services import mapping, tokens
from app.services.care import family_ctx, tell_family
from app.services.context import Ctx, FamilyCtx, ProCtx
from app.services.schedule import day_bounds, items_between, local_date
from app.services.staff import _audit

GOAL_DAYS = 30
AUTO_CONFIRM = timedelta(days=3)

TEXTS = {
    "offer": {"ru": "🤝 Волонтёр {name} ({district}) предлагает помощь. Проверен поликлиникой «{clinic}».\n"
                    "Откройте раздел «Волонтёры», чтобы согласиться или отказаться.",
              "kk": "🤝 Ерікті {name} ({district}) көмек ұсынады. «{clinic}» емханасы тексерген.\n"
                    "Келісу не бас тарту үшін «Еріктілер» бөлімін ашыңыз."},
    "visit": {"ru": "🤝 {name} отметил(а) помощь сегодня{note}. Подтвердите в разделе «Волонтёры».",
              "kk": "🤝 {name} бүгін көмектескенін белгіледі{note}. «Еріктілер» бөлімінде растаңыз."},
}


class VolunteerNotVerifiedError(ForbiddenError):
    code = "volunteer_not_verified"
    message = "Сначала поликлиника должна проверить ваш профиль"


def _counted(v: m.VolunteerVisit, ctx: Ctx) -> bool:
    return v.status == "confirmed" or (v.status == "pending" and ctx.now - v.created_at >= AUTO_CONFIRM)


def visit_view(v: m.VolunteerVisit, ctx: Ctx) -> p.VisitOut:
    return p.VisitOut(id=v.id, link_id=v.link_id, day=v.day, note=v.note or "", status=v.status,  # type: ignore[arg-type]
                      counted=_counted(v, ctx), created_at=v.created_at)


def request_view(r: m.HelpRequest, offered: bool = False) -> p.HelpRequestOut:
    return p.HelpRequestOut(id=r.id, district=r.district, kinds=list(r.kinds or []), note=r.note or "",  # type: ignore[arg-type]
                            status=r.status, created_at=r.created_at, offered=offered)  # type: ignore[arg-type]


def _need_verified(ctx: ProCtx) -> None:
    if ctx.staff.status != "active":
        raise VolunteerNotVerifiedError()


# ---------------------------------------------------------------- семья

async def family_view(ctx: FamilyCtx) -> p.FamilyVolunteersOut:
    care = CareRepo(ctx.session)
    links = await care.family_links(ctx.family.id)
    people = await care.staff_names({lk.volunteer_id for lk in links})
    clinics = {c.id: c.name for c in await care.clinics()}
    visits = await care.visits_for_links([lk.id for lk in links])
    out = []
    for lk in links:
        v = people.get(lk.volunteer_id)
        if v is None:
            continue
        mine = [x for x in visits if x.link_id == lk.id]
        out.append(p.FamilyLinkOut(
            id=lk.id, status=lk.status, message=lk.message or "", request_id=lk.request_id,  # type: ignore[arg-type]
            consent_at=lk.consent_at, created_at=lk.created_at, visits=[visit_view(x, ctx) for x in mine],
            volunteer=p.VolunteerPublic(
                id=v.id, name=v.name, district=v.district or "", about=v.about or "",
                verified=v.status == "active" and v.verified_at is not None,
                clinic_name=clinics.get(v.clinic_id or 0), phone=v.phone if lk.status == "active" else None,
                confirmed_days=sum(_counted(x, ctx) for x in mine))))
    return p.FamilyVolunteersOut(requests=[request_view(r) for r in await care.help_requests(ctx.family.id)],
                                 links=out)


async def create_request(ctx: FamilyCtx, body: p.HelpRequestIn) -> p.HelpRequestOut:
    r = m.HelpRequest(family_id=ctx.family.id, district=body.district, kinds=list(body.kinds), note=body.note,
                      status="open", relative_id=ctx.relative.id)
    ctx.session.add(r)
    await ctx.session.flush()
    await ctx.session.refresh(r)
    await ctx.repo.audit(action="help.create", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="help_request", target_id=r.id)
    return request_view(r)


async def patch_request(ctx: FamilyCtx, req_id: int, body: p.HelpRequestPatchIn) -> p.HelpRequestOut:
    r = await CareRepo(ctx.session).help_request(ctx.family.id, req_id)
    if r is None:
        raise NotFoundError("Просьба не найдена")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        if v is not None:
            setattr(r, k, list(v) if k == "kinds" else v)
    await ctx.session.flush()
    await ctx.session.refresh(r)
    await ctx.repo.audit(action="help.update", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="help_request", target_id=r.id)
    return request_view(r)


async def link_action(ctx: FamilyCtx, link_id: int, body: p.LinkActionIn) -> p.FamilyVolunteersOut:
    care = CareRepo(ctx.session)
    lk = await care.family_link(ctx.family.id, link_id)
    if lk is None:
        raise NotFoundError("Волонтёр не найден")
    if body.action == "accept":
        if lk.status != "requested":
            raise ConflictError("Предложение уже рассмотрено", code="link_not_pending")
        v = await care.staff(lk.volunteer_id)
        if v is None or v.status != "active":
            raise ConflictError("Волонтёр больше не проверен поликлиникой", code="volunteer_not_verified")
        lk.status, lk.consent_at, lk.consent_by = "active", ctx.now, ctx.relative.id
        if lk.request_id is not None:
            r = await care.help_request(ctx.family.id, lk.request_id)
            if r is not None and r.status == "open":
                r.status = "matched"
    elif body.action == "decline":
        if lk.status != "requested":
            raise ConflictError("Предложение уже рассмотрено", code="link_not_pending")
        lk.status = "declined"
    else:
        if lk.status not in ("active", "requested"):
            raise ConflictError("Связь уже завершена", code="link_closed")
        lk.status, lk.ended_at = "ended", ctx.now
    await ctx.repo.audit(action=f"volunteer_link.{body.action}", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="volunteer_link", target_id=lk.id,
                         meta={"volunteer_id": lk.volunteer_id})
    return await family_view(ctx)


async def review_visit(ctx: FamilyCtx, visit_id: int, body: p.ReviewIn) -> p.VisitOut:
    v = await CareRepo(ctx.session).visit(ctx.family.id, visit_id)
    if v is None:
        raise NotFoundError("Отметка не найдена")
    v.status = "confirmed" if body.action == "confirm" else "rejected"
    v.reviewed_by = ctx.relative.id
    await ctx.repo.audit(action=f"visit.{body.action}", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="volunteer_visit", target_id=v.id)
    return visit_view(v, ctx)


# ---------------------------------------------------------------- волонтёр

async def open_requests(ctx: ProCtx) -> list[p.HelpRequestOut]:
    care = CareRepo(ctx.session)
    mine = {lk.request_id for lk in await care.volunteer_links(ctx.staff.id) if lk.status in ("requested", "active")}
    rows = await care.open_help_requests()
    # Сначала свой район
    district = (ctx.staff.district or "").strip().lower()
    rows.sort(key=lambda r: (r.district.strip().lower() != district, -r.id))
    return [request_view(r, offered=r.id in mine) for r in rows]


async def offer(ctx: ProCtx, req_id: int, body: p.OfferIn) -> p.VolunteerLinkOut:
    _need_verified(ctx)
    care = CareRepo(ctx.session)
    r = await care.open_help_request(req_id)
    if r is None:
        raise NotFoundError("Просьба не найдена или уже закрыта")
    if await care.open_link(r.family_id, ctx.staff.id) is not None:
        raise ConflictError("Вы уже предложили помощь этой семье", code="already_offered")
    lk = m.VolunteerLink(family_id=r.family_id, volunteer_id=ctx.staff.id, request_id=r.id, status="requested",
                         message=body.message)
    ctx.session.add(lk)
    try:
        async with ctx.session.begin_nested():
            await ctx.session.flush()
    except IntegrityError as exc:
        raise ConflictError("Вы уже предложили помощь этой семье", code="already_offered") from exc
    clinic = await care.clinic(ctx.staff.clinic_id or 0)
    # Сообщение семье: родственники читаются в контексте этой семьи (имена волонтёру не отдаются).
    await scope_family(ctx.session, r.family_id)
    f = await ctx.repo.family(r.family_id)
    if f is not None:
        await tell_family(ctx.repo, f, f"offer:{lk.id}", lambda lang: TEXTS["offer"][lang].format(
            name=ctx.staff.name, district=ctx.staff.district or "—", clinic=clinic.name if clinic else "—"))
    await _audit(ctx, "volunteer.offer", ctx.staff, family_id=r.family_id, target_type="volunteer_link",
                 target_id=lk.id)
    await ctx.session.refresh(lk)
    return await _link_view(ctx, lk, request=r, visits=[])


async def _elder(ctx: ProCtx, family_id: int) -> p.ElderForVolunteer | None:
    """Только при активной связи. Транзакция переходит в app.family_id семьи."""
    await scope_family(ctx.session, family_id)
    f = await ctx.repo.family(family_id)
    if f is None:
        return None
    fctx = family_ctx(ctx, f)
    start, end = day_bounds(f, ctx.now)
    items = await items_between(fctx, start, end)
    zone_items = [{"time": i.scheduled_at.astimezone(mapping.family(f).zone).strftime("%H:%M"), "title": i.task.title,
                   "type": i.task.type, "status": i.event.status if i.event else "pending"} for i in items]
    return p.ElderForVolunteer(
        elder_name=f.elder_name, home_address=f.home_address, language=f.language,  # type: ignore[arg-type]
        relatives=[p.RelativeBrief(id=r.id, name=r.name, relation=r.relation, phone=r.phone,
                                   telegram_linked=r.telegram_id is not None) for r in f.relatives],
        today=zone_items)


async def _link_view(ctx: ProCtx, lk: m.VolunteerLink, *, request: m.HelpRequest | None,
                     visits: list[m.VolunteerVisit]) -> p.VolunteerLinkOut:
    elder = await _elder(ctx, lk.family_id) if lk.status == "active" else None
    return p.VolunteerLinkOut(id=lk.id, status=lk.status, message=lk.message or "",  # type: ignore[arg-type]
                              request=request_view(request) if request else None, elder=elder,
                              visits=[visit_view(v, ctx) for v in visits if v.link_id == lk.id],
                              created_at=lk.created_at)


async def my_links(ctx: ProCtx) -> list[p.VolunteerLinkOut]:
    care = CareRepo(ctx.session)
    links = await care.volunteer_links(ctx.staff.id)
    reqs = await care.help_requests_by_id({lk.request_id for lk in links if lk.request_id})
    visits = await care.visits_for_links([lk.id for lk in links])
    if any(lk.status == "active" for lk in links):
        await _audit(ctx, "volunteer.view_families", ctx.staff)
    out = []
    for lk in links:
        out.append(await _link_view(ctx, lk, request=reqs.get(lk.request_id or 0), visits=visits))
    return out


async def add_visit(ctx: ProCtx, link_id: int, body: p.VisitIn) -> p.VisitOut:
    _need_verified(ctx)
    care = CareRepo(ctx.session)
    lk = await care.volunteer_link(ctx.staff.id, link_id)
    if lk is None or lk.status != "active":
        raise NotFoundError("Нет активной связи с семьёй")
    await scope_family(ctx.session, lk.family_id)
    f = await ctx.repo.family(lk.family_id)
    if f is None:
        raise NotFoundError("Нет активной связи с семьёй")
    day = local_date(f, ctx.now)
    if await care.visit_on(lk.id, day) is not None:
        raise ConflictError("Сегодня уже отмечено", code="visit_exists")
    v = m.VolunteerVisit(link_id=lk.id, family_id=f.id, volunteer_id=ctx.staff.id, day=day, note=body.note,
                         status="pending", created_at=ctx.now)  # часы домена: правило «3 дня» по ним
    ctx.session.add(v)
    await ctx.session.flush()
    await ctx.session.refresh(v)
    note = f": {body.note}" if body.note else ""
    await tell_family(ctx.repo, f, f"visit:{v.id}",
                      lambda lang: TEXTS["visit"][lang].format(name=ctx.staff.name, note=note))
    await _audit(ctx, "volunteer.visit", ctx.staff, family_id=f.id, target_type="volunteer_visit", target_id=v.id)
    return visit_view(v, ctx)


def _days(ctx: Ctx, visits: list[m.VolunteerVisit]) -> tuple[list[date], int]:
    counted = sorted({v.day for v in visits if _counted(v, ctx)})
    pending = len({v.day for v in visits if v.status == "pending" and not _counted(v, ctx)})
    return counted, pending


def cert_view(c: m.Certificate) -> p.CertificateOut:
    return p.CertificateOut(code=c.code, volunteer_name=c.volunteer_name, clinic_name=c.clinic_name, days=c.days,
                            period_start=c.period_start, period_end=c.period_end, issued_at=c.issued_at,
                            valid=not c.revoked)


async def progress(ctx: ProCtx) -> p.ProgressOut:
    care = CareRepo(ctx.session)
    counted, pending = _days(ctx, await care.volunteer_visits(ctx.staff.id))
    certs = await care.certificates(ctx.staff.id)
    used = max((c.period_end for c in certs if not c.revoked), default=None)
    fresh = [d for d in counted if used is None or d > used]
    return p.ProgressOut(confirmed_days=len(fresh), pending_days=pending, goal=GOAL_DAYS,
                         can_issue=ctx.staff.status == "active" and len(fresh) >= GOAL_DAYS,
                         certificates=[cert_view(c) for c in certs])


async def issue_certificate(ctx: ProCtx) -> p.CertificateOut:
    """30 засчитанных дней после прошлого сертификата → новый сертификат от имени поликлиники."""
    _need_verified(ctx)
    care = CareRepo(ctx.session)
    counted, _ = _days(ctx, await care.volunteer_visits(ctx.staff.id))
    certs = await care.certificates(ctx.staff.id)
    used = max((c.period_end for c in certs if not c.revoked), default=None)
    fresh = [d for d in counted if used is None or d > used]
    if len(fresh) < GOAL_DAYS:
        raise AppError(f"Нужно {GOAL_DAYS} подтверждённых дней, сейчас {len(fresh)}", code="not_enough_days",
                       extra={"days": len(fresh), "goal": GOAL_DAYS})
    clinic = await care.clinic(ctx.staff.clinic_id or 0)
    code = tokens.new_certificate_code()
    while await care.certificate_code_exists(code):  # pragma: no cover - 31^10 вариантов
        code = tokens.new_certificate_code()
    c = m.Certificate(code=code, volunteer_id=ctx.staff.id, clinic_id=clinic.id if clinic else None,
                      volunteer_name=ctx.staff.name, clinic_name=clinic.name if clinic else "", days=len(fresh),
                      period_start=fresh[0], period_end=fresh[-1], revoked=False)
    ctx.session.add(c)
    await ctx.session.flush()
    await ctx.session.refresh(c)
    await _audit(ctx, "certificate.issue", ctx.staff, target_type="certificate", target_id=c.id, days=len(fresh))
    return cert_view(c)


RATING_TOP = 50


def _level(days: int) -> str:
    return "gold" if days >= GOAL_DAYS else "silver" if days >= 14 else "bronze" if days >= 7 else "starter"


async def rating(ctx: Ctx) -> p.RatingOut:
    """Рейтинг проверенных волонтёров по засчитанным дням помощи. Публичный: имя, район, поликлиника,
    число дней, семей и сертификатов. Кому помогали и что делали, здесь нет."""
    care = CareRepo(ctx.session)
    vols = await care.rating_volunteers()
    ids = [v[0] for v in vols]
    if not ids:
        return p.RatingOut(rows=[], volunteers=0, total_days=0)
    visits = await care.rating_visits(ids)
    certs = await care.rating_certificates(ids)
    days: dict[int, set[date]] = {}
    fams: dict[int, set[int]] = {}
    for v in visits:
        if _counted(v, ctx):
            days.setdefault(v.volunteer_id, set()).add(v.day)
            fams.setdefault(v.volunteer_id, set()).add(v.family_id)
    rows = [
        (len(days.get(vid, ())), int(certs.get(vid, 0)), name, vid, district, clinic)
        for vid, name, district, clinic in vols
        if days.get(vid) or certs.get(vid)
    ]
    rows.sort(key=lambda r: (-r[0], -r[1], r[2]))
    out = [
        p.RatingRow(rank=i + 1, volunteer_id=vid, name=name, district=district or "", clinic_name=clinic or "",
                    days=d, families=len(fams.get(vid, ())), certificates=c, level=_level(d))  # type: ignore[arg-type]
        for i, (d, c, name, vid, district, clinic) in enumerate(rows[:RATING_TOP])
    ]
    return p.RatingOut(rows=out, volunteers=len(rows), total_days=sum(r[0] for r in rows))


async def verify_certificate(ctx: Ctx, code: str) -> p.CertificateOut:
    """Публичная проверка по QR: имя волонтёра, поликлиника, дни. Данных семьи здесь нет."""
    c = await CareRepo(ctx.session).certificate_by_code(code.strip().upper()[:16])
    if c is None:
        raise NotFoundError("Сертификат не найден", code="certificate_not_found")
    return cert_view(c)


async def revoke_certificate(ctx: ProCtx, code: str) -> p.CertificateOut:
    care = CareRepo(ctx.session)
    c = await care.certificate_by_code(code.strip().upper()[:16])
    if c is None:
        raise NotFoundError("Сертификат не найден", code="certificate_not_found")
    c.revoked = True
    await _audit(ctx, "certificate.revoke", ctx.staff, target_type="certificate", target_id=c.id)
    return cert_view(c)
