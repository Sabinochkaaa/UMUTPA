"""Устойчивость внешних вызовов: retry с exponential backoff + jitter и circuit breaker.

Circuit breaker для OpenAI: после N подряд ошибок модель считается недоступной на cooldown,
агенты сразу берут шаблон (ТЗ: напоминание звучит и пропуск доходит до семьи без модели).
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable


async def retry_async[T](fn: Callable[[], Awaitable[T]], *, attempts: int = 3, base_delay: float = 0.3,
                      max_delay: float = 5.0, retry_on: tuple[type[BaseException], ...] = (Exception,)) -> T:
    for attempt in range(1, attempts + 1):
        try:
            return await fn()
        except retry_on:
            if attempt == attempts:
                raise
            # full jitter: равномерно в [0, min(max, base·2^n)]
            delay = random.uniform(0, min(max_delay, base_delay * 2 ** (attempt - 1)))  # noqa: S311
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")  # pragma: no cover


class CircuitOpenError(RuntimeError):
    pass


class CircuitBreaker:
    def __init__(self, *, failure_threshold: int = 3, cooldown_seconds: float = 60.0,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> str:
        if self._opened_at is None:
            return "closed"
        if self._clock() - self._opened_at >= self.cooldown_seconds:
            return "half_open"
        return "open"

    def allow(self) -> bool:
        return self.state != "open"

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self.state == "half_open" or self._failures >= self.failure_threshold:
            self._opened_at = self._clock()

    async def call[R](self, fn: Callable[[], Awaitable[R]]) -> R:
        if not self.allow():
            raise CircuitOpenError("circuit open")
        try:
            result = await fn()
        except Exception:
            self.record_failure()
            raise
        self.record_success()
        return result
