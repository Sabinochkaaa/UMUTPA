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
STAFF_AUDIENCE = "umutpa-staff"  # сотрудники: другой audience, токен родственника сюда не подходит и наоборот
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


@dataclass(frozen=True)
class StaffClaims:
    staff_id: int
    role: str
    clinic_id: int | None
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

    def issue_staff(self, *, staff_id: int, role: str, clinic_id: int | None,
                    now: datetime | None = None) -> tuple[str, datetime]:
        now = now or datetime.now(UTC)
        exp = now + self.ttl
        payload = {
            "iss": self._issuer, "aud": STAFF_AUDIENCE, "sub": str(staff_id), "role": role, "clinic": clinic_id,
            "iat": now, "nbf": now, "exp": exp, "jti": uuid.uuid4().hex,
        }
        token = jwt.encode(payload, self._secret, algorithm=ALGORITHM, headers={"kid": _kid(self._secret)})
        return token, exp

    def _decode(self, token: str, audience: str) -> dict[str, object]:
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
            data: dict[str, object] = jwt.decode(
                token, key, algorithms=[ALGORITHM], audience=audience, issuer=self._issuer, leeway=10,
                options={"require": ["exp", "iat", "nbf", "iss", "aud", "sub", "jti"]},
            )
        except jwt.PyJWTError as exc:
            raise TokenError("invalid") from exc
        return data

    def verify_staff(self, token: str) -> StaffClaims:
        data = self._decode(token, STAFF_AUDIENCE)
        try:
            clinic = data.get("clinic")
            return StaffClaims(staff_id=int(str(data["sub"])), role=str(data["role"]),
                               clinic_id=int(str(clinic)) if clinic is not None else None, jti=str(data["jti"]),
                               expires_at=datetime.fromtimestamp(int(str(data["exp"])), tz=UTC))
        except (KeyError, ValueError, TypeError) as exc:
            raise TokenError("invalid") from exc

    def verify(self, token: str) -> Claims:
        data = self._decode(token, AUDIENCE)
        try:
            return Claims(relative_id=int(str(data["sub"])), family_id=int(str(data["fam"])), jti=str(data["jti"]),
                          expires_at=datetime.fromtimestamp(int(str(data["exp"])), tz=UTC))
        except (KeyError, ValueError, TypeError) as exc:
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


# ---------------------------------------------------------------- пароли сотрудников

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1
PASSWORD_ALPHABET = "23456789abcdefghjkmnpqrstuvwxyz"  # noqa: S105 - алфавит, не пароль


def hash_password(password: str) -> str:
    """scrypt из стандартной библиотеки: соль 16 байт, формат scrypt$n$r$p$соль$хеш."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algo, n, r, p, salt, digest = stored.split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                             dklen=len(digest) // 2)
    except (ValueError, TypeError):
        return False
    return secrets.compare_digest(got.hex(), digest)


def new_password() -> str:
    """Временный пароль, который админ или поликлиника передаёт сотруднику: xxxx-xxxx-xxxx (≈60 бит)."""
    return "-".join("".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(4)) for _ in range(3))


def new_certificate_code() -> str:
    return "".join(secrets.choice(FAMILY_CODE_ALPHABET) for _ in range(10))
