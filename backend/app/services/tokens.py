"""JWT кабинета, секретный токен экрана пожилого, код семьи.

JWT: алгоритм зафиксирован (HS256, `none` и прочие отвергаются), обязательны exp/iat/nbf/iss/aud/sub.
Ротация: новые токены подписываются JWT_SECRET; токены со старым ключом (JWT_SECRET_PREVIOUS)
принимаются до истечения. Ключ выбирается по `kid` = отпечаток секрета, сам секрет не раскрывается.

Токен пожилого: secrets.token_urlsafe(32) (256 бит). В БД хранится только SHA-256.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

ALGORITHM = "HS256"
AUDIENCE = "umutpa-cabinet"
FAMILY_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # без 0/O, 1/I/L — как в ТЗ
FAMILY_CODE_LEN = 6
ELDER_TOKEN_BYTES = 32


class TokenError(ValueError):
    pass


@dataclass(frozen=True)
class Claims:
    relative_id: int
    family_id: int
    jti: str
    expires_at: datetime


def _kid(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()[:12]


class JwtService:
    def __init__(self, secret: str, *, issuer: str, ttl: timedelta, previous_secret: str | None = None) -> None:
        if len(secret) < 32:
            raise ValueError("JWT secret too short")
        self._secret = secret
        self._keys = {_kid(secret): secret}
        if previous_secret:
            self._keys[_kid(previous_secret)] = previous_secret
        self._issuer = issuer
        self.ttl = ttl

    def issue(self, *, relative_id: int, family_id: int, now: datetime | None = None) -> tuple[str, datetime]:
        now = now or datetime.now(UTC)
        exp = now + self.ttl
        payload = {
            "iss": self._issuer, "aud": AUDIENCE, "sub": str(relative_id), "fam": family_id,
            "iat": now, "nbf": now, "exp": exp, "jti": uuid.uuid4().hex,
        }
        token = jwt.encode(payload, self._secret, algorithm=ALGORITHM, headers={"kid": _kid(self._secret)})
        return token, exp

    def verify(self, token: str) -> Claims:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise TokenError("malformed") from exc
        if header.get("alg") != ALGORITHM:
            raise TokenError("alg")
        key = self._keys.get(str(header.get("kid", "")))
        if key is None:
            raise TokenError("kid")
        try:
            data = jwt.decode(
                token, key, algorithms=[ALGORITHM], audience=AUDIENCE, issuer=self._issuer, leeway=10,
                options={"require": ["exp", "iat", "nbf", "iss", "aud", "sub", "jti"]},
            )
            return Claims(relative_id=int(data["sub"]), family_id=int(data["fam"]), jti=str(data["jti"]),
                          expires_at=datetime.fromtimestamp(int(data["exp"]), tz=UTC))
        except (jwt.PyJWTError, KeyError, ValueError, TypeError) as exc:
            raise TokenError("invalid") from exc


def new_elder_token() -> str:
    return secrets.token_urlsafe(ELDER_TOKEN_BYTES)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_family_code() -> str:
    return "".join(secrets.choice(FAMILY_CODE_ALPHABET) for _ in range(FAMILY_CODE_LEN))


def normalize_family_code(code: str) -> str | None:
    code = code.strip().upper()
    if len(code) != FAMILY_CODE_LEN or any(c not in FAMILY_CODE_ALPHABET for c in code):
        return None
    return code
