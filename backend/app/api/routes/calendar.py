"""Подписка на расписание в календаре телефона: ICS по секретной ссылке, без входа."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from app.api.context import PublicCtx
from app.core.errors import NotFoundError
from app.core.ratelimit import limit
from app.services import calendar_feed
from app.services import family as family_service

router = APIRouter(prefix="/api", tags=["calendar"])


@router.get("/calendar/{token}.ics", dependencies=[Depends(limit("default"))],
            responses={200: {"content": {"text/calendar": {}}}})
async def calendar(ctx: PublicCtx, token: Annotated[str, Path(max_length=64, pattern=r"^\d+-[0-9a-f]{24}$")]
                   ) -> Response:
    fid = int(token.split("-", 1)[0])
    f = await ctx.repo.family(fid)
    if f is None or not hmac.compare_digest(token, family_service.calendar_token(ctx.settings, f)):
        raise NotFoundError()
    body = calendar_feed.build(f, await ctx.repo.tasks(f.id), ctx.now)
    return Response(body, media_type="text/calendar; charset=utf-8",
                    headers={"Cache-Control": "private, max-age=300",
                             "Content-Disposition": 'inline; filename="umutpa.ics"'})
