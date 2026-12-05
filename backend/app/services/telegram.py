"""Тонкий клиент Telegram Bot API (проверено по документации Bot API 10.3).

- Токен бота только в пути запроса; URL запросов не логируется никогда.
- 429 → TelegramRetryAfter(retry_after), 400/403 → TelegramPermanent (бот заблокирован,
  чат не найден): outbox не ретраит такие сообщения бесконечно.
- Тексты обрезаются до 4096 символов, callback_data — до 64 байт.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.logging import get_logger

log = get_logger("telegram")

API = "https://api.telegram.org"
MAX_TEXT = 4096
MAX_CALLBACK = 64
MAX_DOWNLOAD = 20 * 1024 * 1024


class TelegramError(Exception):
    pass


class TelegramRetryAfter(TelegramError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(f"retry after {retry_after}")
        self.retry_after = retry_after


class TelegramPermanent(TelegramError):
    pass


@dataclass
class Btn:
    text: str
    callback_data: str | None = None
    url: str | None = None

    def as_json(self) -> dict[str, str]:
        out = {"text": self.text[:64]}
        if self.callback_data is not None:
            data = self.callback_data.encode()[:MAX_CALLBACK].decode(errors="ignore")
            out["callback_data"] = data
        elif self.url is not None:
            out["url"] = self.url
        return out


def keyboard(rows: list[list[Btn]]) -> dict[str, Any]:
    return {"inline_keyboard": [[b.as_json() for b in row] for row in rows if row]}


class Telegram(Protocol):
    async def call(self, method: str, payload: dict[str, Any]) -> Any: ...
    async def download(self, file_id: str, max_bytes: int = MAX_DOWNLOAD) -> bytes: ...
    async def aclose(self) -> None: ...


class BotApi:
    def __init__(self, token: str, *, timeout: float = 15.0, base_url: str = API,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._token = token
        self._base = base_url
        self._http = httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=5.0), transport=transport)

    async def call(self, method: str, payload: dict[str, Any]) -> Any:
        try:
            resp = await self._http.post(f"{self._base}/bot{self._token}/{method}", json=payload)
        except httpx.HTTPError as exc:
            log.warning("telegram_network_error", method=method, error=type(exc).__name__)
            raise TelegramError("network") from exc
        try:
            data = resp.json()
        except ValueError as exc:
            raise TelegramError(f"bad response {resp.status_code}") from exc
        if data.get("ok"):
            return data.get("result")
        params = data.get("parameters") or {}
        code = int(data.get("error_code") or resp.status_code)
        log.info("telegram_api_error", method=method, status=code)
        if code == 429:
            raise TelegramRetryAfter(int(params.get("retry_after") or 5))
        if code in (400, 403, 404):
            raise TelegramPermanent(str(data.get("description", ""))[:200])
        raise TelegramError(f"status {code}")

    async def download(self, file_id: str, max_bytes: int = MAX_DOWNLOAD) -> bytes:
        info = await self.call("getFile", {"file_id": file_id})
        path = info.get("file_path") if isinstance(info, dict) else None
        size = int(info.get("file_size") or 0) if isinstance(info, dict) else 0
        if not path or size > max_bytes:
            raise TelegramPermanent("file too large or missing")
        try:
            resp = await self._http.get(f"{self._base}/file/bot{self._token}/{path}")
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise TelegramError("download failed") from exc
        if len(resp.content) > max_bytes:
            raise TelegramPermanent("file too large")
        return resp.content

    async def aclose(self) -> None:
        await self._http.aclose()


class FakeTelegram:
    """Для тестов и запуска без токена: запоминает вызовы, ничего не отправляет."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.files: dict[str, bytes] = {}
        self._next_id = 1000
        self.fail_with: Exception | None = None

    async def call(self, method: str, payload: dict[str, Any]) -> Any:
        if self.fail_with is not None:
            raise self.fail_with
        self.calls.append((method, payload))
        if method in ("sendMessage", "editMessageText"):
            self._next_id += 1
            return {"message_id": self._next_id}
        return True

    async def download(self, file_id: str, max_bytes: int = MAX_DOWNLOAD) -> bytes:
        if file_id not in self.files:
            raise TelegramPermanent("missing")
        return self.files[file_id]

    async def aclose(self) -> None:
        return None

    def sent(self, method: str = "sendMessage") -> list[dict[str, Any]]:
        return [p for name, p in self.calls if name == method]
