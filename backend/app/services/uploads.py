"""Проверка загружаемых файлов по содержимому (magic bytes), а не по имени и Content-Type клиента."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.core.errors import PayloadTooLargeError, UnsupportedMediaError


class Kind(StrEnum):
    image = "image"
    audio = "audio"
    video = "video"
    document = "document"  # анализы и заключения: PDF или фото


@dataclass(frozen=True)
class Sniffed:
    mime: str
    ext: str
    kind: Kind


def sniff(data: bytes) -> Sniffed | None:
    head = data[:64]
    if head.startswith(b"%PDF-"):
        return Sniffed("application/pdf", "pdf", Kind.document)
    if head.startswith(b"\xff\xd8\xff"):
        return Sniffed("image/jpeg", "jpg", Kind.image)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return Sniffed("image/png", "png", Kind.image)
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return Sniffed("image/webp", "webp", Kind.image)
    if head[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1"):
        return Sniffed("image/heic", "heic", Kind.image)
    if head.startswith(b"OggS"):
        return Sniffed("audio/ogg", "ogg", Kind.audio)
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return Sniffed("audio/webm", "webm", Kind.audio)
    if head[4:8] == b"ftyp":  # MP4/M4A (Safari пишет audio/mp4)
        return Sniffed("audio/mp4", "m4a", Kind.audio)
    if head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return Sniffed("audio/mpeg", "mp3", Kind.audio)
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return Sniffed("audio/wav", "wav", Kind.audio)
    return None


def validate(data: bytes, *, kind: Kind, max_bytes: int) -> Sniffed:
    if not data:
        raise UnsupportedMediaError("Пустой файл")
    if len(data) > max_bytes:
        raise PayloadTooLargeError()
    found = sniff(data)
    if kind is Kind.video and found is not None and found.ext in ("m4a", "webm"):
        # Тот же контейнер, что у аудио: MP4 (кружок Telegram, iPhone) и WebM (запись в браузере).
        mime = "video/mp4" if found.ext == "m4a" else "video/webm"
        return Sniffed(mime, "mp4" if found.ext == "m4a" else "webm", Kind.video)
    if kind is Kind.document and found is not None and found.kind is Kind.image:
        return found
    if found is None or found.kind is not kind:
        raise UnsupportedMediaError()
    return found
