"""Сборка ответов API из строк БД: подписанные URL файлов, имена вместо id, статус связи."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from app import schemas as s
from app.db import models as m
from app.services.media import Media
from app.services.tts import voice_key

DEMO_OFFLINE = timedelta(seconds=60)


def phone_status(f: m.Family, now: datetime) -> str:
    if f.last_seen_at is None:
        return "never"
    limit = DEMO_OFFLINE if f.demo_mode else timedelta(minutes=f.offline_minutes)
    return "online" if now - f.last_seen_at <= limit else "offline"


def relative_out(r: m.Relative) -> s.RelativeOut:
    return s.RelativeOut(id=r.id, name=r.name, relation=r.relation, telegram_linked=r.telegram_id is not None,
                         language=r.language, phone=r.phone, email=r.email,  # type: ignore[arg-type]
                         notify_order=r.notify_order)


class Views:
    def __init__(self, media: Media) -> None:
        self.media = media
        self._url_cache: dict[str, str | None] = {}

    async def url(self, key: str | None) -> str | None:
        if not key:
            return None
        if key not in self._url_cache:
            self._url_cache[key] = await self.media.url(key)
        return self._url_cache[key]

    async def family(self, f: m.Family, me: m.Relative, elder_token: str, now: datetime) -> s.FamilyOut:
        rels = sorted(f.relatives, key=lambda r: (r.notify_order, r.id))
        return s.FamilyOut(
            id=f.id, code=f.code, elder_name=f.elder_name, elder_photo_url=await self.url(f.elder_photo_key),
            language=f.language, tz=f.tz, notes=f.notes or "", elder_token=elder_token,  # type: ignore[arg-type]
            last_seen_at=f.last_seen_at, phone_status=phone_status(f, now),  # type: ignore[arg-type]
            miss_minutes_urgent=f.miss_minutes_urgent, miss_minutes_normal=f.miss_minutes_normal,
            offline_minutes=f.offline_minutes, demo_mode=f.demo_mode, voice=voice_key(f.voice),
            relatives=[relative_out(r) for r in rels], me=relative_out(me), elder_email=f.elder_email,
        )

    async def task(self, t: m.Task) -> s.TaskOut:
        photo, audio = await asyncio.gather(self.url(t.photo_key), self.url(t.audio_key))
        return s.TaskOut(
            id=t.id, type=t.type, icon=t.icon, title=t.title, hint=t.hint, photo_url=photo,  # type: ignore[arg-type]
            time=t.time.strftime("%H:%M"), repeat=dict(t.repeat or {"type": "daily"}), urgent=t.urgent,
            active=t.active, phrase=t.phrase, repeat_phrase=t.repeat_phrase, audio_url=audio,
        )

    async def event(self, e: m.Event, relatives: list[m.Relative]) -> s.EventOut:
        names = {r.id: r.name for r in relatives}
        return s.EventOut(
            id=e.id, task_id=e.task_id, scheduled_at=e.scheduled_at, status=e.status,  # type: ignore[arg-type]
            confirmed_at=e.confirmed_at, confirmed_by=e.confirmed_by,  # type: ignore[arg-type]
            confirmed_by_name=e.confirmed_by_name, reminded_count=e.reminded_count, snoozed_until=e.snoozed_until,
            notified_names=[names[i] for i in (e.notified or []) if i in names],
            claimed_by_name=names.get(e.claimed_by) if e.claimed_by else None,
            task=await self.task(e.task),
        )

    async def memory(self, x: m.Memory, author: str | None) -> s.MemoryOut:
        photo, audio = await asyncio.gather(self.url(x.photo_key), self.url(x.audio_key))
        return s.MemoryOut(id=x.id, album=x.album, title=x.title, text=x.text, year=x.year, photo_url=photo,
                           audio_url=audio, author=author, relative_id=x.relative_id, created_at=x.created_at)

    async def card(self, c: m.PeopleCard) -> s.CardOut:
        photo, audio, video = await asyncio.gather(self.url(c.photo_key), self.url(c.audio_key),
                                                   self.url(c.video_key))
        return s.CardOut(id=c.id, name=c.name, relation=c.relation, phrase=c.phrase, photo_url=photo,
                         audio_url=audio, voice_recorded=c.voice_recorded, video_url=video,
                         relative_id=c.relative_id)
