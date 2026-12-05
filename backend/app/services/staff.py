"""Сотрудники: вход, роли, поликлиники, врачи, проверка волонтёров, сводка админа.

Кто что может:
- admin — всё: поликлиники, любые сотрудники и роли, пациенты любой поликлиники, сводка.
- clinic — аккаунт поликлиники: свои врачи (создать, сбросить пароль, заблокировать),
  проверка волонтёров, выбравших эту поликлинику; пациенты — как врач.
- doctor — пациенты своей поликлиники (services.care).
- volunteer — services.volunteers; до проверки поликлиникой — только профиль.

Пароли — scrypt; временный пароль показывается один раз. Каждое действие — в журнал аудита.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

from sqlalchemy.exc import IntegrityError

from app import schemas_pro as p
from app.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError, UnauthorizedError
from app.core.logging import get_logger
from app.db import models as m
from app.repositories.care import CareRepo
from app.services import telegram_auth, tokens
from app.services.context import Ctx, ProCtx

log = get_logger("staff")

_DUMMY_HASH = tokens.hash_password("dummy-password-for-timing")


class ConsentRequiredError(AppError):
    code = "consent_required"
    message = "Нужно согласие"


def view(x: m.Staff, clinic_name: str | None = None) -> p.StaffOut:
    return p.StaffOut(id=x.id, role=x.role, status=x.status, clinic_id=x.clinic_id,  # type: ignore[arg-type]
                      clinic_name=clinic_name, name=x.name, specialty=x.specialty or "", login=x.login,
                      phone=x.phone or "", district=x.district or "", about=x.about or "",
                      telegram_linked=x.telegram_id is not None, verified_at=x.verified_at,
                      last_login_at=x.last_login_at, created_at=x.created_at)


async def view_with_clinic(ctx: Ctx, x: m.Staff) -> p.StaffOut:
    clinic = await CareRepo(ctx.session).clinic(x.clinic_id) if x.clinic_id else None
    return view(x, clinic.name if clinic else None)


def clinic_view(c: m.Clinic, counts: dict[str, int] | None = None) -> p.ClinicOut:
    n = counts or {}
    return p.ClinicOut(id=c.id, name=c.name, city=c.city or "", district=c.district or "", address=c.address or "",
                       phone=c.phone or "", active=c.active, doctors=n.get("doctors", 0),
                       patients=n.get("patients", 0), volunteers=n.get("volunteers", 0), created_at=c.created_at)


async def _audit(ctx: Ctx, action: str, actor: m.Staff | None, *, target_type: str | None = None,
                 target_id: int | None = None, family_id: int | None = None, **meta: object) -> None:
    await ctx.repo.audit(action=action, actor_type="staff", actor_id=actor.id if actor else None, family_id=family_id,
                         target_type=target_type, target_id=target_id,
                         meta={"role": actor.role if actor else None, **meta})


# ---------------------------------------------------------------- вход

async def login(ctx: Ctx, body: p.StaffLoginIn) -> m.Staff:
    """Ошибка одна и та же для «нет такого логина» и «неверный пароль»; хеш считается в обоих случаях."""
    x = await CareRepo(ctx.session).staff_by_login(body.login)
    ok = await asyncio.to_thread(tokens.check_password, body.password, x.password_hash if x else _DUMMY_HASH)
    if x is None or not ok:
        raise UnauthorizedError("Неверный логин или пароль", code="bad_credentials")
    if x.status == "blocked":
        raise ForbiddenError("Аккаунт заблокирован", code="staff_blocked")
    x.last_login_at = ctx.now
    await _audit(ctx, "staff.login", x)
    return x


def _tg_user(ctx: Ctx, init_data: str) -> telegram_auth.TelegramUser:
    token = ctx.settings.telegram_bot_token
    if token is None:
        raise UnauthorizedError("Вход через Telegram не настроен")
    try:
        return telegram_auth.verify_init_data(
            init_data, token.get_secret_value(),
            max_age=timedelta(seconds=ctx.settings.initdata_max_age_seconds), now=ctx.now).user
    except telegram_auth.InitDataError as exc:
        raise UnauthorizedError() from exc


async def login_telegram(ctx: Ctx, body: p.StaffTelegramIn) -> m.Staff | None:
    """Вход из Mini App. Telegram id из ADMIN_TELEGRAM_IDS — администратор (аккаунт создаётся сам)."""
    user = _tg_user(ctx, body.init_data)
    care = CareRepo(ctx.session)
    x = await care.staff_by_telegram(user.id)
    if x is None and user.id in ctx.settings.admin_telegram_ids:
        x = m.Staff(role="admin", status="active", name=(user.first_name or "Admin")[:80], telegram_id=user.id,
                    specialty="", phone="", district="", about="", verified_at=ctx.now)
        ctx.session.add(x)
        await ctx.session.flush()
        await _audit(ctx, "staff.admin_bootstrap", x, target_type="staff", target_id=x.id)
    if x is None:
        return None
    if x.status == "blocked":
        raise ForbiddenError("Аккаунт заблокирован", code="staff_blocked")
    x.last_login_at = ctx.now
    await _audit(ctx, "staff.login", x, telegram=True)
    return x


async def link_telegram(ctx: ProCtx, body: p.StaffTelegramIn) -> p.StaffOut:
    user = _tg_user(ctx, body.init_data)
    other = await CareRepo(ctx.session).staff_by_telegram(user.id) if ctx.is_admin else None
    if other is not None and other.id != ctx.staff.id:
        raise ConflictError("Этот Telegram уже привязан к другому сотруднику", code="telegram_already_linked")
    ctx.staff.telegram_id = user.id
    try:
        async with ctx.session.begin_nested():
            await ctx.session.flush()
    except IntegrityError as exc:
        raise ConflictError("Этот Telegram уже привязан к другому сотруднику", code="telegram_already_linked") from exc
    await _audit(ctx, "staff.telegram_link", ctx.staff)
    return await view_with_clinic(ctx, ctx.staff)


async def change_password(ctx: ProCtx, body: p.PasswordChangeIn) -> None:
    if not await asyncio.to_thread(tokens.check_password, body.old_password, ctx.staff.password_hash):
        raise UnauthorizedError("Старый пароль неверный", code="bad_credentials")
    ctx.staff.password_hash = await asyncio.to_thread(tokens.hash_password, body.new_password)
    await _audit(ctx, "staff.password_change", ctx.staff)


async def signup_volunteer(ctx: Ctx, body: p.VolunteerSignupIn) -> m.Staff:
    """Волонтёр регистрируется сам и выбирает поликлинику: она проверяет его (статус pending → active)."""
    if not body.consent:
        raise ConsentRequiredError("Нужно согласие с правилами волонтёра")
    care = CareRepo(ctx.session)
    clinic = await care.clinic(body.clinic_id)
    if clinic is None or not clinic.active:
        raise NotFoundError("Поликлиника не найдена", code="clinic_not_found")
    if await care.login_taken(body.login):
        raise ConflictError("Такой логин уже занят", code="login_taken")
    tg_id = _tg_user(ctx, body.init_data).id if body.init_data else None
    if tg_id is not None and await care.staff_by_telegram(tg_id) is not None:
        raise ConflictError("Этот Telegram уже привязан", code="telegram_already_linked")
    x = m.Staff(role="volunteer", status="pending", clinic_id=clinic.id, name=body.name, login=body.login,
                password_hash=await asyncio.to_thread(tokens.hash_password, body.password), telegram_id=tg_id,
                phone=body.phone, district=body.district, about=body.about, specialty="", last_login_at=ctx.now)
    ctx.session.add(x)
    try:
        async with ctx.session.begin_nested():
            await ctx.session.flush()
    except IntegrityError as exc:
        raise ConflictError("Такой логин уже занят", code="login_taken") from exc
    await _audit(ctx, "volunteer.signup", x, target_type="staff", target_id=x.id)
    return x


async def public_clinics(ctx: Ctx) -> p.PublicClinicOut:
    clinics = await CareRepo(ctx.session).clinics(active_only=True)
    return p.PublicClinicOut(clinics=[p.ClinicBrief(id=c.id, name=c.name, city=c.city or "",
                                                    district=c.district or "") for c in clinics])


# ---------------------------------------------------------------- поликлиники (админ)

async def _new_account(ctx: ProCtx, *, role: str, name: str, login: str, clinic_id: int | None,
                       specialty: str = "", phone: str = "") -> tuple[m.Staff, str]:
    care = CareRepo(ctx.session)
    if await care.login_taken(login):
        raise ConflictError("Такой логин уже занят", code="login_taken")
    password = tokens.new_password()
    x = m.Staff(role=role, status="active", clinic_id=clinic_id, name=name, login=login, specialty=specialty,
                phone=phone, district="", about="", verified_at=ctx.now, verified_by=ctx.staff.id,
                password_hash=await asyncio.to_thread(tokens.hash_password, password))
    ctx.session.add(x)
    try:
        async with ctx.session.begin_nested():
            await ctx.session.flush()
    except IntegrityError as exc:
        raise ConflictError("Такой логин уже занят", code="login_taken") from exc
    await _audit(ctx, "staff.create", ctx.staff, target_type="staff", target_id=x.id, new_role=role,
                 clinic_id=clinic_id)
    return x, password


async def list_clinics(ctx: ProCtx) -> list[p.ClinicOut]:
    care = CareRepo(ctx.session)
    counts = await care.clinic_counts()
    clinics = await care.clinics() if ctx.is_admin else [c for c in [await care.clinic(ctx.staff.clinic_id or 0)] if c]
    return [clinic_view(c, counts.get(c.id)) for c in clinics]


async def create_clinic(ctx: ProCtx, body: p.ClinicIn) -> p.NewClinicOut:
    c = m.Clinic(name=body.name, city=body.city, district=body.district, address=body.address, phone=body.phone,
                 active=True)
    ctx.session.add(c)
    await ctx.session.flush()
    await _audit(ctx, "clinic.create", ctx.staff, target_type="clinic", target_id=c.id)
    account = None
    if body.login:
        x, password = await _new_account(ctx, role="clinic", name=body.account_name or body.name[:80],
                                         login=body.login, clinic_id=c.id, phone=body.phone)
        account = p.NewPasswordOut(staff=view(x, c.name), password=password)
    return p.NewClinicOut(clinic=clinic_view(c), account=account)


async def patch_clinic(ctx: ProCtx, clinic_id: int, body: p.ClinicPatchIn) -> p.ClinicOut:
    care = CareRepo(ctx.session)
    if not ctx.is_admin and clinic_id != ctx.staff.clinic_id:
        raise NotFoundError("Поликлиника не найдена")
    c = await care.clinic(clinic_id)
    if c is None:
        raise NotFoundError("Поликлиника не найдена")
    data = body.model_dump(exclude_unset=True)
    if not ctx.is_admin:
        data.pop("active", None)  # закрыть поликлинику может только админ
    for k, v in data.items():
        if v is not None:
            setattr(c, k, v)
    await _audit(ctx, "clinic.update", ctx.staff, target_type="clinic", target_id=c.id, fields=sorted(data))
    return clinic_view(c, (await care.clinic_counts()).get(c.id))


# ---------------------------------------------------------------- сотрудники

async def list_staff(ctx: ProCtx, *, role: str | None, status: str | None,
                     clinic_id: int | None) -> list[p.StaffOut]:
    care = CareRepo(ctx.session)
    if not ctx.is_admin:
        clinic_id = ctx.staff.clinic_id
    rows = await care.staff_list(clinic_id=clinic_id, role=role, status=status)
    names = {c.id: c.name for c in await care.clinics()}
    return [view(x, names.get(x.clinic_id or 0)) for x in rows]


async def create_staff(ctx: ProCtx, body: p.StaffIn) -> p.NewPasswordOut:
    """Админ создаёт любого сотрудника; поликлиника — только врачей и только у себя."""
    care = CareRepo(ctx.session)
    clinic_id = body.clinic_id
    if not ctx.is_admin:
        if body.role != "doctor":
            raise ForbiddenError("Поликлиника может добавлять только врачей", code="role_forbidden")
        clinic_id = ctx.staff.clinic_id
    if body.role in ("clinic", "doctor", "volunteer"):
        if clinic_id is None:
            raise AppError("Укажите поликлинику", code="clinic_required")
        if await care.clinic(clinic_id) is None:
            raise NotFoundError("Поликлиника не найдена", code="clinic_not_found")
    else:
        clinic_id = None
    x, password = await _new_account(ctx, role=body.role, name=body.name, login=body.login, clinic_id=clinic_id,
                                     specialty=body.specialty, phone=body.phone)
    return p.NewPasswordOut(staff=await view_with_clinic(ctx, x), password=password)


async def _managed(ctx: ProCtx, staff_id: int) -> m.Staff:
    x = await CareRepo(ctx.session).staff(staff_id)
    if x is None or (not ctx.is_admin and (x.clinic_id != ctx.staff.clinic_id or x.role in ("admin", "clinic"))):
        raise NotFoundError("Сотрудник не найден")
    return x


async def patch_staff(ctx: ProCtx, staff_id: int, body: p.StaffPatchIn) -> p.StaffOut:
    """Роли назначает админ. Поликлиника меняет данные своих врачей и волонтёров, блокирует их."""
    x = await _managed(ctx, staff_id)
    data = body.model_dump(exclude_unset=True)
    if not ctx.is_admin and ({"role", "clinic_id"} & data.keys()):
        raise ForbiddenError("Роли и поликлинику меняет администратор", code="role_forbidden")
    if x.id == ctx.staff.id and (data.get("status") == "blocked" or data.get("role") not in (None, x.role)):
        raise ConflictError("Нельзя заблокировать себя или сменить себе роль", code="self_change")
    if "clinic_id" in data and data["clinic_id"] is not None \
            and await CareRepo(ctx.session).clinic(data["clinic_id"]) is None:
        raise NotFoundError("Поликлиника не найдена", code="clinic_not_found")
    role = data.get("role") or x.role
    clinic_id = data.get("clinic_id", x.clinic_id)
    if role == "admin":
        clinic_id = None
    elif clinic_id is None:
        raise AppError("Укажите поликлинику", code="clinic_required")
    before = {"role": x.role, "status": x.status, "clinic_id": x.clinic_id}
    for k in ("name", "specialty", "phone", "district"):
        if data.get(k) is not None:
            setattr(x, k, data[k])
    x.role, x.clinic_id = role, clinic_id
    if data.get("status"):
        if data["status"] == "active" and x.status == "pending":
            x.verified_at, x.verified_by = ctx.now, ctx.staff.id
        x.status = data["status"]
    await _audit(ctx, "staff.update", ctx.staff, target_type="staff", target_id=x.id, before=before,
                 after={"role": x.role, "status": x.status, "clinic_id": x.clinic_id})
    return await view_with_clinic(ctx, x)


async def reset_password(ctx: ProCtx, staff_id: int) -> p.NewPasswordOut:
    x = await _managed(ctx, staff_id)
    if x.login is None:
        raise ConflictError("У сотрудника вход только через Telegram", code="no_login")
    password = tokens.new_password()
    x.password_hash = await asyncio.to_thread(tokens.hash_password, password)
    await _audit(ctx, "staff.password_reset", ctx.staff, target_type="staff", target_id=x.id)
    return p.NewPasswordOut(staff=await view_with_clinic(ctx, x), password=password)


async def verify_volunteer(ctx: ProCtx, staff_id: int, body: p.VolunteerVerifyIn) -> p.StaffOut:
    x = await _managed(ctx, staff_id)
    if x.role != "volunteer":
        raise NotFoundError("Волонтёр не найден")
    if body.action == "approve":
        x.status, x.verified_at, x.verified_by = "active", ctx.now, ctx.staff.id
    else:
        x.status = "blocked"
    await _audit(ctx, f"volunteer.{body.action}", ctx.staff, target_type="staff", target_id=x.id)
    return await view_with_clinic(ctx, x)


# ---------------------------------------------------------------- сводка

async def stats(ctx: ProCtx, *, rls: bool) -> p.AdminStatsOut:
    from app.services import admin

    base = await admin.stats(ctx.session, ctx.now)
    counts = await CareRepo(ctx.session).admin_counts(ctx.now)
    await _audit(ctx, "admin.stats", ctx.staff)
    return p.AdminStatsOut(**counts, events_24h=base["events_24h"], rls=rls)
