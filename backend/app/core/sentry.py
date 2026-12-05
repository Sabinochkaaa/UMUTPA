"""Sentry (необязательно, включается переменной SENTRY_DSN).

Персональные данные не отправляются: тела запросов, cookies, заголовки, query-параметры,
локальные переменные стека, входы/выходы моделей и SQL-параметры выключены. Путь с токеном
экрана пожилого маскируется в before_send.
"""

from __future__ import annotations

from typing import Any

import sentry_sdk

from .config import Settings
from .logging import mask_path

_OFF: Any = {"mode": "off"}


def _before_send(event: Any, _hint: Any) -> Any:
    request = event.get("request")
    if isinstance(request, dict):
        if isinstance(request.get("url"), str):
            request["url"] = mask_path(request["url"])
        for key in ("data", "cookies", "headers", "query_string", "env"):
            request.pop(key, None)
    if isinstance(event.get("transaction"), str):
        event["transaction"] = mask_path(event["transaction"])
    return event


def init_sentry(settings: Settings) -> bool:
    if settings.sentry_dsn is None:
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn.get_secret_value(),
        environment=settings.env.value,
        release=settings.app_version,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        data_collection={
            "user_info": False,
            "cookies": _OFF,
            "http_headers": {"request": _OFF},
            "http_bodies": [],
            "url_query_params": _OFF,
            "gen_ai": {"inputs": False, "outputs": False},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
        before_send=_before_send,
    )
    return True
