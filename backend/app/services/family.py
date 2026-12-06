"""Семья, вход и права: создание с согласием, вход по коду и initData, настройки,
GDPR — выгрузка и удаление данных семьи."""

from __future__ import annotations

import hashlib
import hmac
from datetime import timedelta
from typing import Any

from sqlalchemy.exc import IntegrityError

from app import schemas as s
from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError, UnauthorizedError
from app.core.logging import get_logger
from app.db import models as m
from app.services import companion, email_auth, geo, telegram_auth, tokens
from app.services.context import Ctx, FamilyCtx
from app.services.media import key_from_url

log = get_logger("family")


class ConsentRequiredError(AppError):
    status_code = 422
    code = "consent_required"
    message = "Нужно согласие на обработку данных"


def _init_user(ctx: Ctx, init_data: str) -> telegram_auth.TelegramUser:
    token = ctx.settings.telegram_bot_token
    if token is None:
        raise UnauthorizedError("Вход через Telegram не настроен")
    try:
        parsed = telegram_auth.verify_init_data(
            init_data, token.get_secret_value(),
            max_age=timedelta(seconds=ctx.settings.initdata_max_age_seconds), now=ctx.now)
    except telegram_auth.InitDataError as exc:
        log.info("initdata_rejected", reason=str(exc))
        raise UnauthorizedError() from exc
    return parsed.user


async def _unique_code(ctx: Ctx) -> str:
    for _ in range(20):
        code = tokens.new_family_code()
        if not await ctx.repo.code_exists(code):
            return code
    raise ConflictError("Не удалось выдать код семьи, попробуйте ещё раз")


def elder_token_of(f: m.Family) -> str:
    return f.elder_token_enc


async def create(ctx: Ctx, body: s.NewFamilyIn, *, bot_telegram_id: int | None = None) -> tuple[m.Family, m.Relative]:
    """Новая семья. bot_telegram_id — id из обновления бота (запрос уже проверен секретом webhook)."""
    if not body.consent:
        raise ConsentRequiredError()
    tg_id: int | None = bot_telegram_id
    if body.init_data:
        tg_id = _init_user(ctx, body.init_data).id
    if tg_id is not None and await ctx.repo.relative_by_telegram(tg_id) is not None:
        raise ConflictError("Этот Telegram уже привязан к семье", code="telegram_already_linked")
    elder_token = tokens.new_elder_token()
    f = m.Family(code=await _unique_code(ctx), elder_token_hash=tokens.hash_token(elder_token),
                 elder_token_enc=elder_token, elder_name=body.elder_name, language=body.language, tz=body.tz,
                 notes="", consent_at=ctx.now, demo_miss_seconds=ctx.settings.demo_miss_seconds,
                 miss_minutes_urgent=15, miss_minutes_normal=30, offline_minutes=5, demo_mode=False,
                 phone_alerted=False)
    me = m.Relative(name=body.relative_name, relation=body.relation, telegram_id=tg_id,
                    language=body.ui_language, notify_order=1)
    f.relatives = [me]
    ctx.session.add(f)
    try:
        await ctx.session.flush()
    except IntegrityError as exc:  # гонка двух запросов с одним initData
        raise ConflictError("Семья уже создана") from exc
    await ctx.repo.audit(action="family.create", actor_type="relative", actor_id=me.id, family_id=f.id,
                         meta={"consent": True, "telegram": tg_id is not None})
    return f, me


async def find_by_code(ctx: Ctx, code: str) -> m.Family:
    norm = tokens.normalize_family_code(code)
    f = await ctx.repo.family_by_code(norm) if norm else None
    if f is None or not f.relatives:
        raise NotFoundError("Код не найден", code="code_not_found")
    return f


def who(f: m.Family) -> s.WhoOut:
    rels = sorted(f.relatives, key=lambda r: (r.notify_order, r.id))
    return s.WhoOut(elder_name=f.elder_name,
                    relatives=[s.WhoRelativeOut(id=r.id, name=r.name, relation=r.relation) for r in rels])


async def login_code(ctx: Ctx, body: s.AuthCodeIn) -> m.Relative | s.WhoOut:
    """Вход на сайте по коду семьи: «Кто вы?» — выбрать себя из участников или войти новым.
    С билетом почты выбранному участнику привязывается подтверждённая почта."""
    f = await find_by_code(ctx, body.code)
    email = email_auth.read_ticket(ctx.settings, body.email_ticket, ctx.now) if body.email_ticket else None
    if body.relative_id is not None:
        me = next((r for r in f.relatives if r.id == body.relative_id), None)
        if me is None:
            raise NotFoundError("Участник не найден", code="relative_not_found")
    elif body.name:
        order = max((r.notify_order for r in f.relatives), default=0) + 1
        me = m.Relative(family_id=f.id, name=body.name, relation=body.relation, telegram_id=None,
                        language=body.ui_language or "ru", notify_order=order)
        ctx.session.add(me)
        await ctx.session.flush()
        await ctx.repo.audit(action="relative.join", actor_type="relative", actor_id=me.id, family_id=f.id)
    else:
        return who(f)
    if email:
        await email_auth.attach(ctx.repo, me, email)
    await ctx.repo.audit(action="auth.code", actor_type="relative", actor_id=me.id, family_id=f.id,
                         meta={"email": bool(email)})
    return me


async def login_email(ctx: Ctx, email: str) -> m.Relative | None:
    rel = await ctx.repo.relative_by_email_hash(email_auth.email_hash(email))
    if rel is not None:
        await ctx.repo.audit(action="auth.email", actor_type="relative", actor_id=rel.id, family_id=rel.family_id)
    return rel


def calendar_token(settings: Settings, f: m.Family) -> str:
    """Секрет ленты календаря. Новая ссылка экрана пожилого меняет и его."""
    sec = settings.jwt_secret.get_secret_value() if settings.jwt_secret else "dev-calendar-secret"
    mac = hmac.new(sec.encode(), f"cal|{f.id}|{f.elder_token_hash}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{f.id}-{mac}"


async def login_telegram(ctx: Ctx, init_data: str) -> m.Relative | None:
    user = _init_user(ctx, init_data)
    rel = await ctx.repo.relative_by_telegram(user.id)
    if rel is not None:
        await ctx.repo.audit(action="auth.telegram", actor_type="relative", actor_id=rel.id,
                             family_id=rel.family_id)
    return rel


async def link_telegram(ctx: Ctx, init_data: str, code: str, relation: str,
                        *, ui_lang: str | None = None) -> m.Relative:
    """Mini App: initData + код семьи. Уже привязан к этой семье — вход; к другой — 409."""
    user = _init_user(ctx, init_data)
    return await attach_relative(ctx, code, telegram_id=user.id, name=user.first_name or "—",
                                 relation=relation, lang=ui_lang or user.language_code)


async def attach_relative(ctx: Ctx, code: str, *, telegram_id: int, name: str, relation: str = "",
                          lang: str | None = None) -> m.Relative:
    """Общая привязка для Mini App и /start <код> в боте."""
    norm = tokens.normalize_family_code(code)
    f = await ctx.repo.family_by_code(norm) if norm else None
    if f is None:
        raise NotFoundError("Код не найден", code="code_not_found")
    existing = await ctx.repo.relative_by_telegram(telegram_id)
    if existing is not None:
        if existing.family_id != f.id:
            raise ConflictError("Этот Telegram уже привязан к другой семье", code="telegram_already_linked")
        return existing
    # Родственник, которого уже завели в кабинете (или демо-родственник), занимает своё место в цепочке
    # оповещения: по совпадению имени, а в демо-семье — первый ещё не привязанный по порядку.
    free = [r for r in sorted(f.relatives, key=lambda r: (r.notify_order, r.id)) if r.telegram_id is None]
    claim = next((r for r in free if r.name.strip().casefold() == name.strip().casefold()), None)
    if claim is None and f.demo_mode and free:
        claim = free[0]
    if claim is not None:
        claim.telegram_id = telegram_id
        await ctx.session.flush()
        await ctx.repo.audit(action="relative.link", actor_type="relative", actor_id=claim.id, family_id=f.id)
        return claim
    order = max((r.notify_order for r in f.relatives), default=0) + 1
    rel = m.Relative(family_id=f.id, name=name[:60], relation=relation[:40], telegram_id=telegram_id,
                     language="kk" if lang == "kk" else "ru", notify_order=order)
    ctx.session.add(rel)
    await ctx.session.flush()
    await ctx.repo.audit(action="relative.link", actor_type="relative", actor_id=rel.id, family_id=f.id)
    return rel


async def view(ctx: FamilyCtx) -> s.FamilyOut:
    out = await ctx.views.family(ctx.family, ctx.relative, elder_token_of(ctx.family), ctx.now)
    out.calendar_url = f"/api/calendar/{calendar_token(ctx.settings, ctx.family)}.ics"
    return out


async def patch(ctx: FamilyCtx, body: s.FamilyPatchIn) -> s.FamilyOut:
    f, me = ctx.family, ctx.relative
    data = body.model_dump(exclude_unset=True)
    if "elder_photo_url" in data:
        new_key = key_from_url(data.pop("elder_photo_url"), f.id)
        if new_key != f.elder_photo_key:
            old, f.elder_photo_key = f.elder_photo_key, new_key
            await ctx.media.delete(old)
    if "ui_language" in data:
        me.language = data.pop("ui_language")
    if "phone" in data:
        me.phone = data.pop("phone") or None
    if "email" in data:
        await email_auth.attach(ctx.repo, me, data.pop("email") or None)
    if "elder_email" in data:
        new_mail = data.pop("elder_email") or None
        if new_mail != f.elder_email:
            f.elder_email = new_mail
            # новая почта близкого: сразу письмо с расписанием для календаря телефона
            from app.services import elder_mail

            await elder_mail.enqueue_calendar(ctx.repo, ctx.settings, f, ctx.now)
    if data.get("voice") and data["voice"] != f.voice:
        f.voice = data.pop("voice")
        await drop_audio(ctx)
    for key in ("elder_name", "language", "tz", "notes", "miss_minutes_urgent", "miss_minutes_normal",
                "offline_minutes", "demo_mode"):
        if key in data and data[key] is not None:
            setattr(f, key, data[key])
    await ctx.repo.audit(action="family.update", actor_type="relative", actor_id=me.id, family_id=f.id,
                         meta={"fields": sorted(body.model_dump(exclude_unset=True))})
    return await view(ctx)


async def drop_audio(ctx: FamilyCtx) -> None:
    """Сменился голос: старые mp3 удаляем, новые озвучатся при ближайшем показе
    (tasks.ensure_audio, cards.speak). Записанный голос родственника не трогаем."""
    keys: list[str | None] = []
    for t in await ctx.repo.tasks(ctx.family.id):
        keys += [t.audio_key, t.repeat_audio_key]
        t.audio_key = t.repeat_audio_key = None
    for c in await ctx.repo.cards(ctx.family.id):
        if not c.voice_recorded:
            keys.append(c.audio_key)
            c.audio_key = None
    await ctx.media.delete(*keys)


async def rotate_elder_link(ctx: FamilyCtx) -> s.FamilyOut:
    """Новая ссылка экрана пожилого: старая перестаёт работать сразу (утерян телефон)."""
    token = tokens.new_elder_token()
    ctx.family.elder_token_hash = tokens.hash_token(token)
    ctx.family.elder_token_enc = token
    await ctx.repo.audit(action="family.rotate_elder_link", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id)
    return await view(ctx)


async def export(ctx: FamilyCtx) -> dict[str, Any]:
    """GDPR: все данные семьи в машиночитаемом виде (без служебных хешей и токенов)."""
    f = ctx.family
    out = await view(ctx)
    data: dict[str, Any] = {
        "exported_at": ctx.now.isoformat(),
        "family": out.model_dump(mode="json", exclude={"elder_token"}),
        "consent_at": f.consent_at.isoformat() if f.consent_at else None,
        "tasks": [(await ctx.views.task(t)).model_dump(mode="json") for t in await ctx.repo.tasks(f.id)],
        "events": [
            {"id": e.id, "task_id": e.task_id, "scheduled_at": e.scheduled_at.isoformat(), "status": e.status,
             "confirmed_at": e.confirmed_at.isoformat() if e.confirmed_at else None,
             "confirmed_by": e.confirmed_by, "confirmed_by_name": e.confirmed_by_name}
            for e in await ctx.repo.all_events(f.id)],
        "cards": [(await ctx.views.card(c)).model_dump(mode="json") for c in await ctx.repo.cards(f.id)],
        "locations": [p.model_dump(mode="json") for p in (await geo.view(ctx)).track],
        "home_address": ctx.family.home_address or "",
        "talks": [t.model_dump(mode="json") for t in await companion.recent(ctx, 3650, limit=None)],
        "memories": [(await ctx.views.memory(x, None)).model_dump(mode="json") for x in await ctx.repo.memories(f.id)],
        "drafts": [{"id": d.id, "status": d.status, "source_text": d.source_text,
                    "created_at": d.created_at.isoformat()} for d in await ctx.repo.all_drafts(f.id)],
        "audit": [{"action": a.action, "actor_type": a.actor_type, "at": a.created_at.isoformat()}
                  for a in await ctx.repo.audit_for_family(f.id)],
    }
    from app.services import care, volunteers  # медкарта и волонтёры (импорт здесь: care использует family)

    data["care"] = (await care.family_view(ctx)).model_dump(mode="json")
    data["volunteers"] = (await volunteers.family_view(ctx)).model_dump(mode="json")
    await ctx.repo.audit(action="family.export", actor_type="relative", actor_id=ctx.relative.id, family_id=f.id)
    return data


async def delete(ctx: FamilyCtx) -> None:
    """GDPR: удалить семью целиком — строки БД каскадом и файлы в Storage. Необратимо."""
    f = ctx.family
    keys = await ctx.repo.media_keys(f.id)
    await ctx.repo.audit(action="family.delete", actor_type="relative", actor_id=ctx.relative.id, family_id=f.id,
                         meta={"files": len(keys)})
    await ctx.repo.delete_family(f.id)
    await ctx.media.delete(*keys)


async def logout_telegram(repo: Any, rel: m.Relative) -> int | None:
    """Выйти из аккаунта в Telegram: отвязать Telegram от родственника, запись в семье остаётся.

    Mini App больше не входит сам по initData, бот перестаёт слать сюда уведомления.
    Вернуться — кодом семьи (в боте или в Mini App). Возвращает отвязанный Telegram id.
    """
    tg_id = rel.telegram_id
    if tg_id is None:
        return None
    await repo.unlink_telegram(rel.family_id, rel.id)
    rel.telegram_id = None  # объект в сессии — в том же состоянии, что и строка
    await repo.audit(action="relative.telegram_logout", actor_type="relative", actor_id=rel.id,
                     family_id=rel.family_id)
    return tg_id


async def leave(ctx: FamilyCtx) -> None:
    """Родственник выходит из семьи (удаляется его запись). Последнего удалить нельзя — удаляйте семью."""
    if len(ctx.family.relatives) <= 1:
        raise ConflictError("Вы последний в семье: удалите семью целиком", code="last_relative")
    await ctx.repo.audit(action="relative.leave", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id)
    await ctx.session.delete(ctx.relative)
