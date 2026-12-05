"""Контекст запроса: request_id доступен в логах, ошибках и исходящих вызовах."""

from __future__ import annotations

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
