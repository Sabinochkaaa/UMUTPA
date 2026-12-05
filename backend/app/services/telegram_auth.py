"""Проверка Telegram Mini App initData строго по core.telegram.org/bots/webapps.

secret_key = HMAC_SHA256(key="WebAppData", msg=bot_token)
data_check_string = все поля кроме `hash`, отсортированные по имени, "key=value" через "\\n"
hash == hex(HMAC_SHA256(key=secret_key, msg=data_check_string)), сравнение hmac.compare_digest.

Сверх ТЗ: срок жизни короче 24 ч (настраивается), отказ при auth_date из будущего,
при повторяющихся ключах и при слишком длинной строке. initDataUnsafe сервер не принимает.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl

MAX_INIT_DATA_LEN = 8192
CLOCK_SKEW = timedelta(seconds=60)


class InitDataError(ValueError):
    """initData не прошла проверку. Причина — только для логов, клиенту не раскрывается."""


@dataclass(frozen=True)
class TelegramUser:
    id: int
    first_name: str
    last_name: str | None
    username: str | None
    language_code: str | None


@dataclass(frozen=True)
class InitData:
    user: TelegramUser
    auth_date: datetime
    start_param: str | None
    hash: str


def _secret_key(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()


def sign(fields: dict[str, str], bot_token: str) -> str:
    """Подпись набора полей (используется в тестах и для проверки)."""
    dcs = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    return hmac.new(_secret_key(bot_token), dcs.encode(), hashlib.sha256).hexdigest()


def verify_init_data(init_data: str, bot_token: str, *, max_age: timedelta,
                     now: datetime | None = None) -> InitData:
    if not init_data or len(init_data) > MAX_INIT_DATA_LEN:
        raise InitDataError("length")
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    except ValueError as exc:
        raise InitDataError("format") from exc
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise InitDataError("duplicate_keys")
    received = fields.pop("hash", None)
    if not received:
        raise InitDataError("no_hash")
    expected = sign(fields, bot_token)
    if not hmac.compare_digest(expected.encode(), received.encode()):
        raise InitDataError("bad_signature")

    now = now or datetime.now(UTC)
    try:
        auth_date = datetime.fromtimestamp(int(fields["auth_date"]), tz=UTC)
    except (KeyError, ValueError, OverflowError) as exc:
        raise InitDataError("auth_date") from exc
    if auth_date > now + CLOCK_SKEW:
        raise InitDataError("auth_date_future")
    if now - auth_date > max_age:
        raise InitDataError("expired")

    try:
        raw_user = json.loads(fields["user"])
        user = TelegramUser(
            id=int(raw_user["id"]),
            first_name=str(raw_user.get("first_name", ""))[:128],
            last_name=(str(raw_user["last_name"])[:128] if raw_user.get("last_name") else None),
            username=(str(raw_user["username"])[:64] if raw_user.get("username") else None),
            language_code=(str(raw_user["language_code"])[:16] if raw_user.get("language_code") else None),
        )
    except (KeyError, ValueError, TypeError) as exc:
        raise InitDataError("user") from exc
    if user.id <= 0:
        raise InitDataError("user_id")

    start_param = fields.get("start_param") or None
    return InitData(user=user, auth_date=auth_date, start_param=start_param, hash=received)
