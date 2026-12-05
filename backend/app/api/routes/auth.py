"""Вход: код семьи, initData Telegram, привязка, создание семьи."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app import schemas as s
from app.api.context import PublicCtx
from app.api.security import get_jwt_service
from app.core.errors import NotFoundError, ServiceUnavailableError
from app.core.ratelimit import enforce, limit
from app.db import models as m
from app.services import email_auth
from app.services import family as family_service
from app.services.mailer import Mailer, MailError
from app.services.tokens import JwtService

router = APIRouter(prefix="/api", tags=["auth"])
JwtDep = Annotated[JwtService, Depends(get_jwt_service)]


def _token(jwt: JwtService, rel: m.Relative) -> str:
    # Срок токена — по реальным часам (их же проверяет PyJWT), а не по часам домена.
    token, _ = jwt.issue(relative_id=rel.id, family_id=rel.family_id)
    return token


@router.post("/auth/code", response_model=s.AuthOut | s.WhoOut, dependencies=[Depends(limit("auth"))])
async def auth_code(body: s.AuthCodeIn, request: Request, ctx: PublicCtx,
                    jwt: JwtDep) -> s.AuthOut | s.WhoOut:
    """Код семьи → «Кто вы?» (need_who) → повтор с relative_id или name нового участника → токен."""
    try:
        me = await family_service.login_code(ctx, body)
    except NotFoundError:
        enforce(request, "auth_code_fail")
        raise
    if isinstance(me, s.WhoOut):
        return me
    return s.AuthOut(token=_token(jwt, me))


@router.post("/auth/email/start", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(limit("auth"))])
async def auth_email_start(body: s.EmailStartIn, request: Request, ctx: PublicCtx) -> Response:
    """Письмо с 6-значным кодом. Ответ одинаковый, есть такая почта в семьях или нет."""
    mailer: Mailer | None = request.app.state.mailer
    if mailer is None:
        raise email_auth.EmailNotConfiguredError()
    enforce(request, "email", body.email)
    subject, text = email_auth.letter(body.ui_language, email_auth.code_for(ctx.settings, body.email, ctx.now))
    try:
        await mailer.send(body.email, subject, text)
    except MailError as exc:
        raise ServiceUnavailableError("Не удалось отправить письмо, попробуйте позже") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/auth/email/verify", response_model=s.AuthOut | s.EmailTicketOut,
             dependencies=[Depends(limit("auth"))])
async def auth_email_verify(body: s.EmailVerifyIn, request: Request, ctx: PublicCtx,
                            jwt: JwtDep) -> s.AuthOut | s.EmailTicketOut:
    """Верный код: почта уже в семье — вход; новая — билет для входа по коду семьи."""
    if not email_auth.check_code(ctx.settings, body.email, body.code, ctx.now):
        enforce(request, "auth_code_fail")
        raise email_auth.BadEmailCodeError()
    rel = await family_service.login_email(ctx, body.email)
    if rel is None:
        return s.EmailTicketOut(email_ticket=email_auth.ticket(ctx.settings, body.email, ctx.now))
    return s.AuthOut(token=_token(jwt, rel))


@router.post("/auth/telegram", response_model=s.AuthOut | s.NeedCodeOut, dependencies=[Depends(limit("auth"))])
async def auth_telegram(body: s.AuthTelegramIn, ctx: PublicCtx,
                        jwt: JwtDep) -> s.AuthOut | s.NeedCodeOut:
    rel = await family_service.login_telegram(ctx, body.init_data)
    if rel is None:
        return s.NeedCodeOut()
    return s.AuthOut(token=_token(jwt, rel))


@router.post("/auth/telegram/link", response_model=s.AuthOut, dependencies=[Depends(limit("auth"))])
async def link_telegram(body: s.LinkTelegramIn, request: Request, ctx: PublicCtx,
                        jwt: JwtDep) -> s.AuthOut:
    try:
        rel = await family_service.link_telegram(ctx, body.init_data, body.code, body.relation)
    except NotFoundError:
        enforce(request, "auth_code_fail")
        raise
    return s.AuthOut(token=_token(jwt, rel))


@router.post("/families", response_model=s.NewFamilyOut, status_code=status.HTTP_200_OK,
             dependencies=[Depends(limit("families"))])
async def create_family(body: s.NewFamilyIn, ctx: PublicCtx,
                        jwt: JwtDep) -> s.NewFamilyOut:
    f, me = await family_service.create(ctx, body)
    return s.NewFamilyOut(token=_token(jwt, me), code=f.code, elder_token=f.elder_token_enc)
