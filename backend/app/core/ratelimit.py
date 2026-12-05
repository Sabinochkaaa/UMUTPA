"""Rate limiting: скользящее окно в памяти процесса.

Достаточно для одного инстанса (так и задеплоено: планировщику нужен один воркер).
При горизонтальном масштабировании хранилище меняется на Redis — интерфейс тот же.
Ключ: IP клиента (uvicorn --proxy-headers берёт его из X-Forwarded-For прокси Railway)
плюс область (auth, drafts, voice, poll) и, где есть, идентификатор субъекта.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Request

from app.core.errors import AppError


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"
    message = "Слишком много запросов, попробуйте позже"


@dataclass(frozen=True)
class Rule:
    limit: int
    window_seconds: float


class SlidingWindowLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic, max_keys: int = 100_000) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._clock = clock
        self._max_keys = max_keys

    def hit(self, key: str, rule: Rule) -> float | None:
        """None — разрешено; иначе через сколько секунд можно повторить."""
        now = self._clock()
        q = self._hits.get(key)
        if q is None:
            if len(self._hits) >= self._max_keys:
                self._evict(now)
            q = self._hits[key] = deque()
        while q and now - q[0] >= rule.window_seconds:
            q.popleft()
        if len(q) >= rule.limit:
            return rule.window_seconds - (now - q[0])
        q.append(now)
        return None

    def _evict(self, now: float) -> None:
        for k in [k for k, q in self._hits.items() if not q or now - q[-1] > 3600]:
            del self._hits[k]
        if len(self._hits) >= self._max_keys:
            self._hits.clear()

    def reset(self) -> None:
        self._hits.clear()


RULES: dict[str, Rule] = {
    "auth": Rule(10, 60),              # вход по коду и initData: перебор кода семьи
    "auth_code_fail": Rule(20, 3600),  # неудачные коды с одного IP за час
    "families": Rule(5, 3600),         # создание семей
    "email": Rule(5, 900),             # письма с кодом: на одну почту с одного IP
    "drafts": Rule(20, 60),            # вызовы модели — это деньги
    "voice": Rule(20, 60),
    "uploads": Rule(30, 60),
    "poll": Rule(30, 60),              # экран опрашивает раз в 10–15 с
    "elder": Rule(60, 60),
    "webhook": Rule(600, 60),
    "default": Rule(300, 60),
}


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def enforce(request: Request, scope: str, subject: str | None = None) -> None:
    limiter: SlidingWindowLimiter = request.app.state.rate_limiter
    if not request.app.state.settings.rate_limit_enabled:
        return
    rule = RULES[scope]
    key = f"{scope}:{client_ip(request)}" + (f":{subject}" if subject else "")
    retry_after = limiter.hit(key, rule)
    if retry_after is not None:
        seconds = max(1, int(retry_after))
        raise RateLimitedError(extra={"retry_after": seconds}, headers={"Retry-After": str(seconds)})


def limit(scope: str) -> Callable[[Request], None]:
    """Зависимость FastAPI: `dependencies=[Depends(limit("auth"))]`."""

    def dep(request: Request) -> None:
        enforce(request, scope)

    return dep
