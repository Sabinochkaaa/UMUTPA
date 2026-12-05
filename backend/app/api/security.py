"""Зависимости авторизации.

- Кабинет: `Authorization: Bearer <jwt>` → Claims (relative_id, family_id). Каждый запрос
  к данным фильтруется по family_id из токена, а не из параметров запроса (защита от IDOR).
- Экран пожилого: секретный токен в пути; в БД ищется по SHA-256 (этап 5).
- Webhook Telegram: X-Telegram-Bot-Api-Secret-Token сверяется через compare_digest.
"""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, Header, Request

from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.logging import get_logger
from app.services.tokens import Claims, JwtService, StaffClaims, TokenError

log = get_logger("auth")


def get_jwt_service(request: Request) -> JwtService:
    service: JwtService | None = request.app.state.jwt
    if service is None:
        raise UnauthorizedError("Вход не настроен")
    return service


async def get_claims(
    request: Request,
    jwt_service: Annotated[JwtService, Depends(get_jwt_service)],
    authorization: Annotated[str | None, Header()] = None,
) -> Claims:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedError()
    token = authorization[7:].strip()
    try:
        claims = jwt_service.verify(token)
    except TokenError as exc:
        log.info("jwt_rejected", reason=str(exc))
        raise UnauthorizedError() from exc
    request.state.family_id = claims.family_id
    return claims


ClaimsDep = Annotated[Claims, Depends(get_claims)]


def verify_webhook_secret(
    request: Request,
    x_telegram_bot_api_secret_token: Annotated[str | None, Header()] = None,
) -> None:
    secret = request.app.state.settings.telegram_webhook_secret
    if secret is None or x_telegram_bot_api_secret_token is None or not hmac.compare_digest(
        x_telegram_bot_api_secret_token.encode(), secret.get_secret_value().encode()
    ):
        log.warning("webhook_secret_mismatch")
        raise ForbiddenError()


async def get_staff_claims(
    request: Request,
    jwt_service: Annotated[JwtService, Depends(get_jwt_service)],
    authorization: Annotated[str | None, Header()] = None,
) -> StaffClaims:
    """Токен сотрудника (audience umutpa-staff). Токен родственника здесь не принимается."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedError()
    try:
        return jwt_service.verify_staff(authorization[7:].strip())
    except TokenError as exc:
        log.info("staff_jwt_rejected", reason=str(exc))
        raise UnauthorizedError() from exc


StaffClaimsDep = Annotated[StaffClaims, Depends(get_staff_claims)]
