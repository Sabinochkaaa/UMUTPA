"""Webhook Telegram и метрики."""

from __future__ import annotations

import hmac
import json
import time
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select

from app.api.deps import DatabaseDep, SettingsDep
from app.api.security import verify_webhook_secret
from app.core.errors import AppError, NotFoundError, UnauthorizedError
from app.core.ratelimit import limit
from app.db import models as m
from app.db.session import scope_system

router = APIRouter(tags=["ops"])
STARTED = time.monotonic()


@router.post("/tg/webhook", include_in_schema=False,
             dependencies=[Depends(verify_webhook_secret), Depends(limit("webhook"))])
async def telegram_webhook(request: Request, background: BackgroundTasks) -> Response:
    bot = getattr(request.app.state, "bot", None)
    if bot is None:  # бот не настроен (нет токена): принять и забыть, чтобы Telegram не ретраил
        return Response(status_code=200)
    try:
        update: Any = json.loads(await request.body())
    except ValueError as exc:
        raise AppError("Некорректный JSON", code="invalid_json") from exc
    if isinstance(update, dict) and await bot.accept(update):
        background.add_task(bot.process, update)
    return Response(status_code=200)


@router.get("/metrics", include_in_schema=False, response_class=PlainTextResponse)
async def metrics(request: Request, db: DatabaseDep, settings: SettingsDep,
                  authorization: Annotated[str | None, Header()] = None) -> PlainTextResponse:
    """Метрики в формате Prometheus. В staging/production — только с METRICS_TOKEN."""
    token = settings.metrics_token
    if settings.is_deployed and token is None:
        raise NotFoundError()
    if token is not None:
        expected = f"Bearer {token.get_secret_value()}"
        if authorization is None or not hmac.compare_digest(authorization.encode(), expected.encode()):
            raise UnauthorizedError()
    lines: list[str] = []

    def gauge(name: str, value: float, help_text: str, labels: str = "") -> None:
        if f"# HELP {name} " not in "\n".join(lines):
            lines.extend([f"# HELP {name} {help_text}", f"# TYPE {name} gauge"])
        lines.append(f"{name}{labels} {value}")

    gauge("umutpa_uptime_seconds", round(time.monotonic() - STARTED, 1), "Process uptime")
    async for session in db.session():
        await scope_system(session)
        families = (await session.execute(select(func.count()).select_from(m.Family))).scalar_one()
        gauge("umutpa_families", families, "Families")
        rows = await session.execute(select(m.Notification.status, func.count()).group_by(m.Notification.status))
        for status_, count in rows.all():
            gauge("umutpa_notifications", count, "Outbox notifications by status", f'{{status="{status_}"}}')
        rows = await session.execute(select(m.Event.status, func.count())
                                     .where(m.Event.scheduled_at >= func.now() - func.make_interval(0, 0, 0, 1))
                                     .group_by(m.Event.status))
        for status_, count in rows.all():
            gauge("umutpa_events_24h", count, "Events in the last 24h by status", f'{{status="{status_}"}}')
        state = await session.get(m.SchedulerState, "tick")
        if state is not None and state.last_success_at is not None:
            gauge("umutpa_scheduler_last_success_timestamp", state.last_success_at.timestamp(),
                  "Last successful scheduler run (unix time)")
            gauge("umutpa_scheduler_runs", state.runs, "Scheduler runs")
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
