"""Контекст запроса для роутов: кабинет (JWT), экран пожилого (токен в пути), публичные входы.

Изоляция семей в два слоя: сервисы фильтруют по family_id из токена, а сессия получает
`app.family_id` для RLS-политик в PostgreSQL (защита в глубину).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Path, Request
from sqlalchemy import text

from app.api.deps import SessionDep
from app.api.security import ClaimsDep
from app.core.errors import NotFoundError, UnauthorizedError
from app.core.ratelimit import enforce
from app.db.session import scope_family, scope_system
from app.repositories import Repo
from app.services.context import Ctx, FamilyCtx
from app.services.tokens import hash_token


def _base(request: Request) -> dict[str, object]:
    state = request.app.state
    return {"settings": state.settings, "media": state.media, "now": state.clock()}


async def public_ctx(request: Request, session: SessionDep) -> Ctx:
    """Вход и создание семьи: поиск по коду/Telegram ID идёт по всем семьям (системный контекст)."""
    await scope_system(session)
    return Ctx(session=session, **_base(request))  # type: ignore[arg-type]


async def cabinet_ctx(request: Request, claims: ClaimsDep, session: SessionDep) -> FamilyCtx:
    await scope_family(session, claims.family_id)
    repo = Repo(session)
    family = await repo.family(claims.family_id)
    me = await repo.relative(claims.family_id, claims.relative_id) if family else None
    if family is None or me is None:  # семью удалили или родственник вышел — токен больше не действует
        raise UnauthorizedError()
    enforce(request, "default", subject=f"r{me.id}")
    return FamilyCtx(session=session, family=family, me=me, **_base(request))  # type: ignore[arg-type]


async def elder_ctx(request: Request, session: SessionDep,
                    token: Annotated[str, Path(min_length=20, max_length=128)]) -> FamilyCtx:
    await scope_system(session)
    family = await Repo(session).family_by_token_hash(hash_token(token))
    if family is None:
        raise NotFoundError()
    # Дальше — только данные этой семьи.
    await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
    await scope_family(session, family.id)
    request.state.family_id = family.id
    return FamilyCtx(session=session, family=family, **_base(request))  # type: ignore[arg-type]


PublicCtx = Annotated[Ctx, Depends(public_ctx)]
CabinetCtx = Annotated[FamilyCtx, Depends(cabinet_ctx)]
ElderCtx = Annotated[FamilyCtx, Depends(elder_ctx)]
