"""Распознавание речи через gpt-transcribe.

Передаём только язык пожилого и русский (не все четыре): так меньше ошибок.
Подсказки `keywords` нужны: без них «іштім» слышится как «естім».
"""

from __future__ import annotations

import logging

from openai import BadRequestError

from .openai_client import Models, ai_enabled, breaker, client

log = logging.getLogger("ai")

KEYWORDS = {
    "kk": ["иә", "іштім", "ішкенмін", "жасадым", "болды", "дайын", "кейін", "кейінірек",
           "қазір емес", "жоқ", "дәрі", "іштім бе", "ішкенмін бе"],
    "ru": ["да", "выпила", "выпил", "сделала", "сделал", "готово", "позже", "потом",
           "не сейчас", "нет", "таблетка", "я пила", "я уже выпила"],
    "tr": ["evet", "içtim", "yaptım", "tamam", "sonra", "şimdi değil", "hayır", "ilaç", "içtim mi"],
    "en": ["yes", "took it", "done", "later", "not now", "no", "pill", "did I take"],
}

FALLBACK_MODEL = "gpt-4o-transcribe"


def _langs(lang: str) -> list[str]:
    return [lang] if lang == "ru" else [lang, "ru"]


async def transcribe(audio: bytes, filename: str, lang: str, timeout: float = 15.0) -> str | None:
    """Текст или None. filename с расширением (answer.webm, voice.ogg): по нему
    сервис понимает формат. Голосовые Telegram приходят в .ogg (opus)."""
    if not ai_enabled() or not audio or not breaker.allow():
        return None
    langs = _langs(lang)
    words = [w for code in langs for w in KEYWORDS.get(code, [])]
    try:
        try:
            resp = await client().audio.transcriptions.create(
                model=Models.stt, file=(filename, audio), languages=langs,
                keywords=words, timeout=timeout,
            )
        except BadRequestError as exc:
            # Если код языка или параметр отклонены: запасная модель из проверок первого часа.
            log.warning("stt %s rejected (%s), trying %s", Models.stt, type(exc).__name__, FALLBACK_MODEL)
            resp = await client().audio.transcriptions.create(
                model=FALLBACK_MODEL, file=(filename, audio), language=lang,
                prompt=", ".join(KEYWORDS.get(lang, [])), timeout=timeout,
            )
        breaker.record_success()
        return (resp.text or "").strip() or None
    except Exception as exc:
        breaker.record_failure()
        log.warning("stt failed: %s", type(exc).__name__)
        return None
