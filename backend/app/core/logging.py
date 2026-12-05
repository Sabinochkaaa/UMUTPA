"""Структурированные JSON-логи (structlog) без персональных данных и секретов.

- request_id / correlation_id из contextvars попадают в каждую запись запроса.
- Ключи с секретами и персональными данными заменяются на "[redacted]".
- Токен экрана пожилого в пути (`/api/elder/<token>/...`, `/e/<token>`) маскируется.
- Стандартный logging (uvicorn, sqlalchemy, openai) идёт через тот же рендерер.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog

SENSITIVE_KEYS = frozenset({
    "authorization", "cookie", "set-cookie", "password", "token", "access_token", "refresh_token",
    "secret", "api_key", "openai_api_key", "jwt", "init_data", "initdata", "hash", "phone",
    "telegram_bot_token", "x-telegram-bot-api-secret-token", "text", "audio", "image",
    "notes", "elder_name", "name", "title", "hint", "phrase", "code",
})

_TOKEN_IN_PATH = re.compile(r"(/api/elder/|/e/)[^/?#]+")
_BOT_TOKEN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b")
_OPENAI_KEY = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")


def mask_path(path: str) -> str:
    return _TOKEN_IN_PATH.sub(r"\1***", path)


def scrub_text(value: str) -> str:
    value = _BOT_TOKEN.sub("[redacted-bot-token]", value)
    value = _OPENAI_KEY.sub("[redacted-api-key]", value)
    return mask_path(value)


def _redact(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        return value
    if isinstance(value, dict):
        return {k: ("[redacted]" if str(k).lower() in SENSITIVE_KEYS else _redact(v, depth + 1))
                for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_redact(v, depth + 1) for v in value]
    if isinstance(value, str):
        return scrub_text(value)
    return value


def redact_processor(_: Any, __: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    for key in list(event_dict):
        if key.lower() in SENSITIVE_KEYS:
            event_dict[key] = "[redacted]"
        else:
            event_dict[key] = _redact(event_dict[key])
    return event_dict


def configure_logging(level: str = "INFO", *, json: bool = True) -> None:
    shared: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        redact_processor,
    ]
    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer() if json else structlog.dev.ConsoleRenderer()
    )

    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, renderer],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())

    # Свой access-лог с маскировкой пути пишет middleware; встроенный uvicorn выключаем.
    logging.getLogger("uvicorn.access").handlers.clear()
    logging.getLogger("uvicorn.access").propagate = False
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # SQL с параметрами не логируем никогда.
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return structlog.stdlib.get_logger(name)  # type: ignore[no-any-return]
