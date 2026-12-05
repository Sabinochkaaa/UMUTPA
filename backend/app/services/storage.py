"""Хранилище файлов (аудио напоминаний, голоса близких, фото).

Production: Supabase Storage, приватный бакет, доступ только по подписанным URL с коротким TTL.
Локальная разработка и тесты: память процесса (MemoryStorage). Локальная папка media/
на Railway не используется: файловая система контейнера эфемерна.

Ключ объекта: f"{family_id}/{kind}/{uuid}.{ext}" — без персональных данных в имени.
"""

from __future__ import annotations

import uuid
from typing import Protocol
from urllib.parse import quote

import httpx

from app.core.logging import get_logger
from app.services.resilience import retry_async

log = get_logger("storage")

SIGNED_URL_TTL_SECONDS = 15 * 60


class StorageError(RuntimeError):
    pass


def object_key(family_id: int, kind: str, ext: str) -> str:
    return f"{family_id}/{kind}/{uuid.uuid4().hex}.{ext.lstrip('.')}"


class Storage(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> str: ...
    async def signed_url(self, key: str, ttl_seconds: int = SIGNED_URL_TTL_SECONDS) -> str: ...
    async def delete(self, keys: list[str]) -> None: ...
    async def probe(self) -> dict[str, str]: ...
    async def aclose(self) -> None: ...


def auth_headers(key: str) -> dict[str, str]:
    """Заголовки для Storage API.

    Новые ключи Supabase (`sb_secret_...`) не JWT: их передают только в `apikey`,
    не в `Authorization: Bearer`. Старый service_role (JWT) — в обоих заголовках.
    """
    if key.startswith("sb_"):
        return {"apikey": key}
    return {"apikey": key, "Authorization": f"Bearer {key}"}


class SupabaseStorage:
    def __init__(self, base_url: str, service_key: str, bucket: str, *, timeout: float = 15.0) -> None:
        self._base = base_url.rstrip("/") + "/storage/v1"
        self._bucket = bucket
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=5.0),
            headers=auth_headers(service_key),
        )

    def _path(self, key: str) -> str:
        return f"{quote(self._bucket)}/{quote(key)}"

    async def put(self, key: str, data: bytes, content_type: str) -> str:
        async def call() -> None:
            r = await self._client.post(f"{self._base}/object/{self._path(key)}", content=data,
                                        headers={"Content-Type": content_type, "x-upsert": "false",
                                                 "cache-control": "private, max-age=900"})
            if r.status_code >= 500:
                raise httpx.HTTPStatusError("storage 5xx", request=r.request, response=r)
            if r.status_code >= 400:
                raise StorageError(f"upload failed: {r.status_code}")

        await retry_async(call, attempts=3, retry_on=(httpx.TransportError, httpx.HTTPStatusError))
        return key

    async def signed_url(self, key: str, ttl_seconds: int = SIGNED_URL_TTL_SECONDS) -> str:
        r = await self._client.post(f"{self._base}/object/sign/{self._path(key)}", json={"expiresIn": ttl_seconds})
        if r.status_code != 200:
            raise StorageError(f"sign failed: {r.status_code}")
        signed = str(r.json().get("signedURL") or r.json().get("signedUrl") or "")
        if not signed:
            raise StorageError("sign failed: empty")
        if signed.startswith("http"):
            return signed
        return f"{self._base}/{signed.lstrip('/')}"

    async def delete(self, keys: list[str]) -> None:
        if not keys:
            return
        r = await self._client.request("DELETE", f"{self._base}/object/{quote(self._bucket)}", json={"prefixes": keys})
        if r.status_code >= 400:
            log.warning("storage_delete_failed", status=r.status_code, count=len(keys))

    async def ensure_bucket(self) -> None:
        """Создаёт приватный бакет, если его нет (первый деплой на новый проект Supabase)."""
        try:
            r = await self._client.get(f"{self._base}/bucket/{quote(self._bucket)}")
            if r.status_code == 200:
                return
            r = await self._client.post(f"{self._base}/bucket",
                                        json={"id": self._bucket, "name": self._bucket, "public": False})
            log.info("storage_bucket_created" if r.status_code < 400 else "storage_bucket_create_failed",
                     bucket=self._bucket, status=r.status_code)
        except httpx.HTTPError as exc:
            log.warning("storage_bucket_check_failed", error_type=type(exc).__name__)

    async def probe(self) -> dict[str, str]:
        """Диагностика без секретов: коды ответов Storage на запись, подпись и удаление пробного файла."""
        key = "_probe/check.txt"
        out: dict[str, str] = {"bucket": self._bucket}
        try:
            r = await self._client.get(f"{self._base}/bucket/{quote(self._bucket)}")
            out["bucket_status"] = str(r.status_code)
            r = await self._client.post(f"{self._base}/object/{self._path(key)}", content=b"ok",
                                        headers={"Content-Type": "text/plain", "x-upsert": "true"})
            out["upload_status"] = str(r.status_code)
            if r.status_code >= 400:
                out["upload_error"] = str(r.json().get("message") or r.json().get("error") or "")[:120]
            r = await self._client.post(f"{self._base}/object/sign/{self._path(key)}", json={"expiresIn": 60})
            out["sign_status"] = str(r.status_code)
            await self.delete([key])
        except Exception as exc:  # noqa: BLE001 — диагностика не должна падать
            out["error"] = type(exc).__name__
        return out

    async def aclose(self) -> None:
        await self._client.aclose()


class MemoryStorage:
    """Для разработки и тестов. Отдаёт URL на /media/_dev/<key> — только вне production."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    async def put(self, key: str, data: bytes, content_type: str) -> str:
        self.objects[key] = (data, content_type)
        return key

    async def signed_url(self, key: str, ttl_seconds: int = SIGNED_URL_TTL_SECONDS) -> str:
        if key not in self.objects:
            raise StorageError("not found")
        return f"/media/_dev/{key}"

    async def delete(self, keys: list[str]) -> None:
        for k in keys:
            self.objects.pop(k, None)

    async def probe(self) -> dict[str, str]:
        return {"bucket": "memory", "upload_status": "200"}

    async def aclose(self) -> None:
        return None
