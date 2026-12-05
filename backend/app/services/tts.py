"""Озвучка. Аудио готовится заранее, при подтверждении задачи.

Основной путь — ElevenLabs (модель eleven_v3 понимает казахский, language_code="kk"):
четыре голоса на выбор семьи, два женских и два мужских (VOICES). Если ключа ElevenLabs нет
или сервис не ответил — gpt-4o-mini-tts: голоса под английский, в `instructions` задаём
медленный тёплый тон и язык, чтобы акцент был меньше.
"""

from __future__ import annotations

import asyncio
import logging
import os
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx

from .openai_client import Models, ai_enabled, breaker, client
from .resilience import CircuitBreaker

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


async def synthesize(text: str, lang: str, timeout: float = 25.0, voice: str | None = None) -> bytes | None:
    """mp3 или None, если ключей нет или сервисы не ответили (тогда экран говорит
    голосом браузера, а напоминание всё равно показывается)."""
    if not text.strip():
        return None
    data = await _elevenlabs(text, lang, voice, timeout)
    if data is not None:
        return data
    if not ai_enabled() or not breaker.allow():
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


# Голоса ElevenLabs. Отобраны по разборчивости казахской фразы напоминания
# (озвучка → распознавание → сравнение с текстом), две фразы на голос.
VOICES: dict[str, dict[str, str]] = {
    "matilda": {"id": "XrExE9yKIg1WjnnlVkGX", "gender": "female", "name": "Matilda"},
    "lily": {"id": "pFZP5JQG7iQjIQuC4Bku", "gender": "female", "name": "Lily"},
    "brian": {"id": "nPczCjzI2devNBz1zQrb", "gender": "male", "name": "Brian"},
    "abyl": {"id": "rQOBu7YxCDxGiFdTm28w", "gender": "male", "name": "Abyl"},
}
DEFAULT_VOICE = "matilda"
EL_API = "https://api.elevenlabs.io"
# На тарифе ElevenLabs не больше 3 одновременных запросов: оставляем один про запас.
_el_slots = asyncio.Semaphore(int(os.getenv("ELEVENLABS_CONCURRENCY", "2")))
el_breaker = CircuitBreaker()


def elevenlabs_enabled() -> bool:
    return bool(os.getenv("ELEVENLABS_API_KEY")) and os.getenv("AI_DISABLED") not in ("1", "true")


def tts_enabled() -> bool:
    return elevenlabs_enabled() or ai_enabled()


def voice_key(voice: str | None) -> str:
    v = (voice or os.getenv("ELEVENLABS_VOICE") or DEFAULT_VOICE).strip().lower()
    return v if v in VOICES else DEFAULT_VOICE


async def _elevenlabs(text: str, lang: str, voice: str | None, timeout: float) -> bytes | None:
    if not elevenlabs_enabled() or not el_breaker.allow():
        return None
    vid = VOICES[voice_key(voice)]["id"]
    body = {"text": text, "model_id": os.getenv("ELEVENLABS_MODEL", "eleven_v3"),
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}
    if lang in ("kk", "ru", "tr", "en"):
        body["language_code"] = lang
    try:
        async with _el_slots, httpx.AsyncClient(timeout=timeout) as http:
            r = await http.post(f"{EL_API}/v1/text-to-speech/{vid}", params={"output_format": "mp3_44100_128"},
                                headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}, json=body)
        if r.status_code != 200 or not r.content:
            raise RuntimeError(f"elevenlabs {r.status_code}")
        el_breaker.record_success()
        log.info("tts elevenlabs voice=%s lang=%s bytes=%d", voice_key(voice), lang, len(r.content))
        return r.content
    except Exception as exc:
        el_breaker.record_failure()
        log.warning("elevenlabs failed: %s", type(exc).__name__)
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


# Куда сохранять готовое аудио. Сервер подставляет Supabase Storage (app.services.media);
# без него — локальная папка (только разработка: на Railway файловая система эфемерна).
MediaSink = Callable[[bytes, str], Awaitable[str]]
_sink: MediaSink | None = None


def set_media_sink(sink: MediaSink | None) -> None:
    global _sink
    _sink = sink


async def synthesize_to_media(text: str, lang: str, timeout: float = 25.0, voice: str | None = None) -> str | None:
    """Ключ/адрес сохранённого mp3 или None (нет ключа, сбой модели, открыт circuit breaker)."""
    data = await synthesize(text, lang, timeout, voice)
    if data is None:
        return None
    try:
        if _sink is not None:
            return await _sink(data, "mp3")
        return await asyncio.to_thread(save_media, data, "mp3")
    except Exception as exc:  # хранилище недоступно: экран скажет текст голосом браузера
        log.error("tts audio not saved (storage): %s: %s", type(exc).__name__, exc)
        return None
