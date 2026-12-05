"""Озвучка через gpt-4o-mini-tts. Аудио готовится заранее, при подтверждении задачи.

Голоса настроены под английский: в `instructions` задаём медленный тёплый тон
и язык, чтобы акцент был меньше. Модель работает до 6 января 2027 года.
"""

from __future__ import annotations

import asyncio
import logging
import os
import uuid
from pathlib import Path

from .openai_client import Models, ai_enabled, breaker, client

log = logging.getLogger("ai")

MEDIA_DIR = Path(os.getenv("MEDIA_DIR", "media"))

VOICE_INSTRUCTIONS = {
    "kk": "Speak Kazakh. Calm, warm and slow, like a caring grandchild talking to an elderly person. "
          "Pronounce Kazakh letters ә, ғ, қ, ң, ө, ұ, ү, һ, і clearly. Short pause after the name.",
    "ru": "Говори по-русски. Спокойно, тепло и медленно, как заботливый родственник с пожилым человеком. "
          "Короткая пауза после имени.",
    "tr": "Türkçe konuş. Sakin, sıcak ve yavaş; yaşlı birine şefkatle hitap eder gibi. İsimden sonra kısa bir duraklama.",
    "en": "Speak English. Calm, warm and slow, like a caring relative talking to an elderly person. "
          "Short pause after the name.",
}


async def synthesize(text: str, lang: str, timeout: float = 25.0) -> bytes | None:
    """mp3 или None, если ключа нет или сервис не ответил (тогда экран говорит
    голосом браузера, а напоминание всё равно показывается)."""
    if not ai_enabled() or not text.strip() or not breaker.allow():
        return None
    try:
        resp = await client().audio.speech.create(
            model=Models.tts,
            voice=Models.tts_voice,
            input=text,
            instructions=VOICE_INSTRUCTIONS.get(lang, VOICE_INSTRUCTIONS["ru"]),
            response_format="mp3",
            speed=0.9,
            timeout=timeout,
        )
        breaker.record_success()
        return resp.content
    except Exception as exc:
        breaker.record_failure()
        log.warning("tts failed: %s", type(exc).__name__)
        return None


def save_media(data: bytes, ext: str, subdir: str = "audio") -> str:
    """Пишет файл в media/<subdir>/ и возвращает адрес вида /media/audio/<uuid>.mp3."""
    folder = MEDIA_DIR / subdir
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext.lstrip('.')}"
    (folder / name).write_bytes(data)
    return f"/media/{subdir}/{name}"


def delete_media(url: str | None) -> None:
    if not url or not url.startswith("/media/"):
        return
    rel = Path(url.removeprefix("/media/"))
    if ".." in rel.parts:
        return
    (MEDIA_DIR / rel).unlink(missing_ok=True)


async def synthesize_to_media(text: str, lang: str, timeout: float = 25.0) -> str | None:
    data = await synthesize(text, lang, timeout)
    if data is None:
        return None
    return await asyncio.to_thread(save_media, data, "mp3")
