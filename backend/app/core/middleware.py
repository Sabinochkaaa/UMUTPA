"""ASGI-middleware: request-id, correlation-id и access-лог с маскировкой пути.

Чистый ASGI (без BaseHTTPMiddleware): не буферизует тело и не ломает фоновые задачи.
"""

from __future__ import annotations

import re
import time
import uuid

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .context import request_id_var
from .logging import get_logger, mask_path

log = get_logger("access")

REQUEST_ID_HEADER = "x-request-id"
CORRELATION_ID_HEADER = "x-correlation-id"
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_QUIET_PATHS = ("/health/live", "/health/ready", "/metrics")


def _incoming_id(scope: Scope, name: str) -> str | None:
    for key, value in scope.get("headers", []):
        if key.decode("latin-1").lower() == name:
            candidate = value.decode("latin-1")
            # Чужой id принимаем только безопасного вида: иначе это вектор log injection.
            return candidate if _SAFE_ID.match(candidate) else None
    return None


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex
        correlation_id = _incoming_id(scope, CORRELATION_ID_HEADER) or _incoming_id(scope, REQUEST_ID_HEADER) \
            or request_id
        token = request_id_var.set(request_id)
        structlog.contextvars.bind_contextvars(request_id=request_id, correlation_id=correlation_id)

        path = mask_path(scope.get("path", ""))
        method = scope.get("method", "")
        started = time.perf_counter()
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers.append((REQUEST_ID_HEADER.encode(), request_id.encode()))
                headers.append((CORRELATION_ID_HEADER.encode(), correlation_id.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 1)
            if not (path in _QUIET_PATHS and status_code < 400):
                level = "error" if status_code >= 500 else "warning" if status_code >= 400 else "info"
                getattr(log, level)("http_request", method=method, path=path, status=status_code,
                                    duration_ms=duration_ms)
            structlog.contextvars.unbind_contextvars("request_id", "correlation_id")
            request_id_var.reset(token)
