"""Health-эндпоинты для Railway и внешнего мониторинга.

- /health/live  — процесс жив (без зависимостей), для рестарта контейнера.
- /health/ready — готов обслуживать: база отвечает за 2 секунды. 503, если нет.
- /health/scheduler — планировщик работал не позже 3 минут назад. 503, если нет.
Ответы не раскрывают версии зависимостей и тексты ошибок.
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Request, Response, status

from app.core.logging import get_logger
from app.services.scheduler import scheduler_health

from .deps import DatabaseDep, SettingsDep

router = APIRouter(prefix="/health", tags=["health"])
log = get_logger("health")

DB_TIMEOUT_SECONDS = 2.0


@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(db: DatabaseDep, settings: SettingsDep, response: Response) -> dict[str, Any]:
    checks: dict[str, str] = {}
    try:
        await asyncio.wait_for(db.ping(), timeout=DB_TIMEOUT_SECONDS)
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 — любая ошибка БД означает «не готов»
        log.warning("readiness_db_failed", error_type=type(exc).__name__)
        checks["database"] = "fail"
    ok = all(v == "ok" for v in checks.values())
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if ok else "fail", "checks": checks, "rls": "on" if db.rls_active else "off",
            "version": settings.app_version[:12]}


@router.get("/scheduler")
async def scheduler(db: DatabaseDep, settings: SettingsDep, request: Request, response: Response) -> dict[str, Any]:
    """Для внешнего монитора (UptimeRobot/Better Stack): 503, если планировщик молчит > 3 минут."""
    if not settings.scheduler_enabled:
        return {"status": "disabled"}
    try:
        info = await asyncio.wait_for(scheduler_health(db, request.app.state.clock()), timeout=DB_TIMEOUT_SECONDS)
    except Exception as exc:  # noqa: BLE001
        log.warning("scheduler_health_failed", error_type=type(exc).__name__)
        info = {"status": "fail"}
    if info["status"] != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {k: v for k, v in info.items() if k != "last_error"}
