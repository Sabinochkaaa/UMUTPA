"""Файлы семьи в Storage: загрузка, подписанные ссылки, разбор ссылок от клиента.

В БД хранится ключ объекта (`{family_id}/{kind}/{uuid}.{ext}`), наружу — подписанный URL
на 15 минут. Клиент может прислать обратно любой выданный ему URL (например, photo_url после
загрузки): из него извлекается ключ и проверяется, что он принадлежит этой же семье.
"""

from __future__ import annotations

import re
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar

from app.core.errors import AppError
from app.core.logging import get_logger
from app.services.storage import Storage, StorageError, object_key

log = get_logger("media")

media_family_id: ContextVar[int | None] = ContextVar("media_family_id", default=None)

_KEY_RE = re.compile(r"(?P<key>(?P<fam>\d+)/(?P<kind>photo|audio|voice|video|tmp)/[0-9a-f]{32}\.[a-z0-9]{2,5})")
DEMO_PREFIX = "/demo/"  # статические демо-картинки фронтенда


class ForeignMediaError(AppError):
    status_code = 400
    code = "invalid_media"
    message = "Файл не найден"


def key_from_url(url: str | None, family_id: int) -> str | None:
    """Ключ из ссылки клиента. None — ссылки нет. Чужая семья или мусор — ошибка 400."""
    if not url:
        return None
    if url.startswith(DEMO_PREFIX) and len(url) < 80 and re.fullmatch(r"/demo/[\w.-]+", url):
        return url
    m = _KEY_RE.search(url)
    if m is None or int(m.group("fam")) != family_id:
        raise ForeignMediaError()
    return m.group("key")


URL_CACHE_SECONDS = 600  # подпись живёт 15 минут, отдаём закешированную не старше 10


class Media:
    def __init__(self, storage: Storage, clock: Callable[[], float] = time.monotonic) -> None:
        self.storage = storage
        self._clock = clock
        self._cache: dict[str, tuple[float, str]] = {}

    async def put(self, family_id: int, kind: str, data: bytes, mime: str, ext: str) -> str:
        key = object_key(family_id, kind, ext)
        await self.storage.put(key, data, mime)
        return key

    async def url(self, key: str | None) -> str | None:
        if not key:
            return None
        if key.startswith(DEMO_PREFIX):
            return key
        now = self._clock()
        hit = self._cache.get(key)
        if hit is not None and hit[0] > now:
            return hit[1]
        try:
            url = await self.storage.signed_url(key)
        except StorageError:
            log.warning("media_sign_failed")
            return None
        if len(self._cache) > 5000:
            self._cache = {k: v for k, v in self._cache.items() if v[0] > now}
        self._cache[key] = (now + URL_CACHE_SECONDS, url)
        return url

    async def delete(self, *keys: str | None) -> None:
        real = [k for k in keys if k and not k.startswith(DEMO_PREFIX)]
        for k in real:
            self._cache.pop(k, None)
        if real:
            try:
                await self.storage.delete(real)
            except StorageError:
                log.warning("media_delete_failed", count=len(real))

    def tts_sink(self) -> Callable[[bytes, str], Awaitable[str]]:
        """Для agents/services.tts: аудио пишется в папку текущей семьи (contextvar)."""

        async def sink(data: bytes, ext: str) -> str:
            fam = media_family_id.get()
            if fam is None:
                raise RuntimeError("media_family_id is not set")
            return await self.put(fam, "audio", data, "audio/mpeg", ext)

        return sink
