"""Вход: код семьи, initData Telegram, привязка, создание семьи."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app import schemas as s
from app.api.context import PublicCtx
from app.api.security import get_jwt_service
from app.core.errors import NotFoundError
from app.core.ratelimit import enforce, limit
from app.db import models as m
from app.services import family as family_service
from app.services.tokens import JwtService

router = APIRouter(prefix="/api", tags=["auth"])
JwtDep = Annotated[JwtService, Depends(get_jwt_service)]


def _token(jwt: JwtService, rel: m.Relative) -> str:
    # Срок токена — по реальным часам (их же проверяет PyJWT), а не по часам домена.
    token, _ = jwt.issue(relative_id=rel.id, family_id=rel.family_id)
    return token


@router.post("/auth/code", response_model=s.AuthOut, dependencies=[Depends(limit("auth"))])
async def auth_code(body: s.AuthCodeIn, request: Request, ctx: PublicCtx,
                    jwt: JwtDep) -> s.AuthOut:
    try:
        _, me = await family_service.login_code(ctx, body.code)
    except NotFoundError:
        enforce(request, "auth_code_fail")
        raise
    return s.AuthOut(token=_token(jwt, me))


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
