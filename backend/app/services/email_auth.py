"""Вход по почте: одноразовый 6-значный код в письме.

Код не хранится: это HMAC(секрет, почта, 10-минутное окно), проверяются текущее и прошлое окно
(код живёт 10–20 минут). Перебор режут лимиты на IP. Почта, ещё не привязанная к семье,
получает «билет» — подписанную почту со сроком: его предъявляют вместе с кодом семьи,
и почта привязывается к выбранному родственнику.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from datetime import datetime

from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, UnauthorizedError
from app.db import models as m
from app.repositories import Repo

WINDOW = 600
TICKET_TTL = 3600


class EmailNotConfiguredError(AppError):
    status_code = 503
    code = "email_not_configured"
    message = "Вход по почте пока не настроен"


class BadEmailCodeError(UnauthorizedError):
    code = "bad_email_code"
    message = "Код неверный или устарел"


def normalize(email: str) -> str:
    return email.strip().lower()


def email_hash(email: str) -> str:
    return hashlib.sha256(("email:" + normalize(email)).encode()).hexdigest()


def _secret(settings: Settings) -> bytes:
    sec = settings.jwt_secret.get_secret_value() if settings.jwt_secret else "dev-email-secret"
    return ("email-otp:" + sec).encode()


def code_for(settings: Settings, email: str, now: datetime, shift: int = 0) -> str:
    window = int(now.timestamp()) // WINDOW - shift
    mac = hmac.new(_secret(settings), f"{normalize(email)}|{window}".encode(), hashlib.sha256).digest()
    return f"{int.from_bytes(mac[:8], 'big') % 1_000_000:06d}"


def check_code(settings: Settings, email: str, code: str, now: datetime) -> bool:
    code = "".join(ch for ch in code if ch.isdigit())
    return any(hmac.compare_digest(code, code_for(settings, email, now, shift)) for shift in (0, 1))


def ticket(settings: Settings, email: str, now: datetime) -> str:
    exp = int(now.timestamp()) + TICKET_TTL
    body = f"{normalize(email)}|{exp}"
    mac = hmac.new(_secret(settings), b"ticket|" + body.encode(), hashlib.sha256).hexdigest()[:32]
    return base64.urlsafe_b64encode(f"{body}|{mac}".encode()).decode().rstrip("=")


def read_ticket(settings: Settings, value: str, now: datetime) -> str:
    """Почта из билета или 401."""
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        email, exp, mac = raw.rsplit("|", 2)
        expected = hmac.new(_secret(settings), f"ticket|{email}|{exp}".encode(), hashlib.sha256).hexdigest()[:32]
        if hmac.compare_digest(mac, expected) and int(exp) >= int(now.timestamp()):
            return email
    except (ValueError, UnicodeDecodeError):
        pass
    raise UnauthorizedError("Подтверждение почты устарело, запросите код снова", code="bad_email_ticket")


async def attach(repo: Repo, rel: m.Relative, email: str | None) -> None:
    """Записать почту родственнику (None — убрать). Одна почта — один родственник."""
    if not email:
        rel.email = rel.email_hash = None
        return
    h = email_hash(email)
    other = await repo.relative_by_email_hash(h)
    if other is not None and other.id != rel.id:
        raise ConflictError("Эта почта уже привязана к другому участнику", code="email_taken")
    old = rel.email, rel.email_hash
    rel.email, rel.email_hash = normalize(email), h
    # В кабинете RLS не показывает чужие семьи: уникальность проверяет сама база.
    try:
        async with repo.s.begin_nested():
            await repo.s.flush()
    except IntegrityError as exc:
        rel.email, rel.email_hash = old
        raise ConflictError("Эта почта уже привязана к другому участнику", code="email_taken") from exc


def letter(lang: str, code: str) -> tuple[str, str]:
    if lang == "kk":
        return (f"Umutpa: кіру коды {code}",
                f"Umutpa-ға кіру коды: {code}\n\nКод 10 минут жарамды. Егер сіз сұрамаған болсаңыз, хатты елемеңіз.")
    return (f"Umutpa: код входа {code}",
            f"Код для входа в Umutpa: {code}\n\nКод действует 10 минут. Если вы его не запрашивали, "
            "просто проигнорируйте письмо.")
