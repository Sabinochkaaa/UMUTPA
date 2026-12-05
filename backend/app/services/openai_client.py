"""Один ключ OpenAI на всех агентов. Ключ только на сервере (.env).

Если ключа нет или модель не ответила, агенты берут шаблон:
`with_fallback` никогда не бросает исключение наружу.
"""

from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from typing import Any, Awaitable, Callable, TypeVar

from openai import AsyncOpenAI

log = logging.getLogger("ai")

T = TypeVar("T")


class Models:
    text = os.getenv("OPENAI_TEXT_MODEL", "gpt-6.1-terra")
    tts = os.getenv("OPENAI_TTS_MODEL", "gpt-4o-mini-tts")
    tts_voice = os.getenv("OPENAI_TTS_VOICE", "marin")
    stt = os.getenv("OPENAI_STT_MODEL", "gpt-transcribe")


def ai_enabled() -> bool:
    return bool(os.getenv("OPENAI_API_KEY")) and os.getenv("AI_DISABLED") not in ("1", "true")


@lru_cache(maxsize=1)
def client() -> AsyncOpenAI:
    return AsyncOpenAI(max_retries=1)


async def structured(*, name: str, schema: dict, system: str,
                     input: str | list, timeout: float = 20.0) -> dict:
    """Responses API, ответ строго по JSON-схеме (Structured Outputs)."""
    resp = await client().responses.create(
        model=Models.text,
        instructions=system,
        input=input,
        text={"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}},
        timeout=timeout,
    )
    return json.loads(resp.output_text)


async def with_fallback(label: str, run: Callable[[], Awaitable[T]],
                        fallback: Callable[[], T]) -> tuple[T, bool]:
    """(значение, сделано_моделью). Ошибку модели пишем в лог и отдаём шаблон."""
    if not ai_enabled():
        return fallback(), False
    try:
        return await run(), True
    except Exception as exc:  # noqa: BLE001 — любая ошибка модели ведёт к шаблону
        log.warning("ai %s failed: %s", label, exc)
        return fallback(), False


def strict_object(properties: dict[str, Any]) -> dict:
    """JSON-схема для strict-режима: все поля обязательны, лишних нет."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }
