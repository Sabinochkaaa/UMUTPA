"""HTTP-защита: security headers, лимит тела запроса.

CSP рассчитана на собранный фронтенд без inline-скриптов: свои скрипты, telegram-web-app.js,
шрифты Google, медиа из Supabase Storage по подписанным URL. frame-ancestors разрешает
Telegram Web (web.telegram.org) — там Mini App открывается во фрейме; X-Frame-Options не ставим,
он не умеет списки и сломал бы Telegram Web. Referrer-Policy: no-referrer — в адресе экрана
пожилого секретный токен.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.errors import error_body

TELEGRAM_FRAME_ANCESTORS = "https://web.telegram.org https://*.telegram.org"


def build_csp(settings: Settings) -> str:
    storage = ""
    if settings.supabase_url is not None:
        storage = " " + str(settings.supabase_url).rstrip("/")
    debug_cdn = "" if settings.is_production else " https://cdn.jsdelivr.net"  # eruda по ?debug=1
    directives = {
        "default-src": "'self'",
        "script-src": f"'self' https://telegram.org{debug_cdn}",
        "style-src": "'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src": "'self' https://fonts.gstatic.com",
        "img-src": f"'self' data: blob: https://tile.openstreetmap.org{storage}",  # карта: тайлы OSM
        "media-src": f"'self' blob: data:{storage}",
        "connect-src": f"'self'{storage}",
        "worker-src": "'self'",
        "manifest-src": "'self'",
        "frame-ancestors": f"'self' {TELEGRAM_FRAME_ANCESTORS}",
        "frame-src": "'none'",
        "object-src": "'none'",
        "base-uri": "'self'",
        "form-action": "'self'",
    }
    csp = "; ".join(f"{k} {v}" for k, v in directives.items())
    if settings.is_deployed:
        csp += "; upgrade-insecure-requests"
    return csp


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        headers = {
            "content-security-policy": build_csp(settings),
            "x-content-type-options": "nosniff",
            "referrer-policy": "no-referrer",
            # Микрофон нужен экрану пожилого и записи голоса; Wake Lock — экрану пожилого.
            "permissions-policy": "microphone=(self), camera=(), geolocation=(), payment=(), usb=(), "
                                  "screen-wake-lock=(self), interest-cohort=()",
            "cross-origin-opener-policy": "same-origin",
            "cross-origin-resource-policy": "same-origin",
        }
        if settings.is_deployed:
            headers["strict-transport-security"] = "max-age=63072000; includeSubDomains"
        self._headers = [(k.encode(), v.encode()) for k, v in headers.items()]
        self._api_headers = [(b"cache-control", b"no-store")]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_api = scope.get("path", "").startswith(("/api/", "/tg/"))

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                existing = {k.lower() for k, _ in message.get("headers", [])}
                extra = [h for h in self._headers if h[0] not in existing]
                if is_api and b"cache-control" not in existing:
                    extra += self._api_headers
                message["headers"] = [*message.get("headers", []), *extra]
            await send(message)

        await self.app(scope, receive, send_wrapper)


class BodySizeLimitMiddleware:
    """413 до чтения лишнего: проверяет Content-Length и считает фактические байты потока."""

    def __init__(self, app: ASGIApp, *, default_limit: int, upload_limit: int,
                 upload_paths: tuple[str, ...] = ("/api/uploads/", "/voice", "/api/drafts")) -> None:
        self.app = app
        self.default_limit = default_limit
        self.upload_limit = upload_limit
        self.upload_paths = upload_paths

    def _limit(self, path: str) -> int:
        return self.upload_limit if any(p in path for p in self.upload_paths) else self.default_limit

    async def _reject(self, send: Send) -> None:
        import json

        body = json.dumps(error_body(413, "payload_too_large", "Слишком большой запрос")).encode()
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self._limit(scope.get("path", ""))
        for key, value in scope.get("headers", []):
            if key == b"content-length":
                try:
                    if int(value) > limit:
                        await self._reject(send)
                        return
                except ValueError:
                    await self._reject(send)
                    return
        received = 0
        started = False
        rejected = False

        async def limited_receive() -> Message:
            nonlocal received, rejected
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    # Отвечаем 413 сразу: фреймворк может перехватить исключение и ответить 400.
                    if not started and not rejected:
                        rejected = True
                        await self._reject(send)
                    raise _TooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if rejected:
                return  # ответ 413 уже отправлен
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _TooLarge:
            if not started and not rejected:
                await self._reject(send)


class _TooLarge(Exception):
    pass
