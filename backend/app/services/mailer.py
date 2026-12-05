"""Письма: код входа по почте и оповещения родственникам без Telegram.

Провайдер — Resend (HTTP API, ключ RESEND_API_KEY). Без ключа вне staging/production
письмо пишется в лог (код входа виден разработчику), в staging/production вход по почте
отвечает 503, а письма-оповещения помечаются как неотправленные.
"""

from __future__ import annotations

import base64
from typing import Protocol

import httpx

from app.core.config import Environment, Settings
from app.core.logging import get_logger

log = get_logger("mailer")

RESEND_URL = "https://api.resend.com/emails"


class MailError(Exception):
    """Письмо не ушло (сеть, отказ провайдера)."""


Attachment = tuple[str, bytes]  # имя файла, содержимое


class Mailer(Protocol):
    async def send(self, to: str, subject: str, text: str, attachments: list[Attachment] | None = None) -> None: ...
    async def aclose(self) -> None: ...


class ResendMailer:
    def __init__(self, api_key: str, sender: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._sender = sender
        self._http = httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0), transport=transport,
                                       headers={"Authorization": f"Bearer {api_key}"})

    async def send(self, to: str, subject: str, text: str, attachments: list[Attachment] | None = None) -> None:
        body: dict[str, object] = {"from": self._sender, "to": [to], "subject": subject, "text": text}
        if attachments:
            body["attachments"] = [{"filename": name, "content": base64.b64encode(data).decode()}
                                   for name, data in attachments]
        try:
            resp = await self._http.post(RESEND_URL, json=body)
        except httpx.HTTPError as exc:
            raise MailError(type(exc).__name__) from exc
        if resp.status_code >= 300:
            log.warning("mail_rejected", status=resp.status_code)
            raise MailError(f"status {resp.status_code}")

    async def aclose(self) -> None:
        await self._http.aclose()


class LogMailer:
    """Разработка и тесты: письма копятся в памяти и пишутся в лог."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.attachments: list[list[Attachment]] = []

    async def send(self, to: str, subject: str, text: str, attachments: list[Attachment] | None = None) -> None:
        self.sent.append((to, subject, text))
        self.attachments.append(attachments or [])
        log.info("mail_dev", subject=subject, text=text)

    async def aclose(self) -> None:
        return None


def make_mailer(settings: Settings) -> Mailer | None:
    if settings.resend_api_key is not None:
        return ResendMailer(settings.resend_api_key.get_secret_value(), settings.email_from)
    if settings.env in (Environment.staging, Environment.production):
        return None
    return LogMailer()
