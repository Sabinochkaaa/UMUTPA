"""Демо-семья «Сәуле апа» с неделей истории (раздел 10). При старте сервера — если DEMO_FAMILY
(по умолчанию да, в том числе в production: создаётся один раз, если её нет) или SEED_DEMO=1.
Сброс (--reset) в production запрещён. Повторный запуск ничего не меняет.

Вход в кабинет демо-семьи — по коду 7K2Q9M; ссылка экрана пожилого видна в кабинете
(токен случайный и в логи не пишется).

    SEED_DEMO=1 python -m scripts.seed_demo
    SEED_DEMO=1 python -m scripts.seed_demo --reset   # удалить демо-семью и создать заново (перед репетицией)
"""

from __future__ import annotations

import asyncio
import sys

from app import demo_data
from app.agents import texts
from app.core.config import Settings, get_settings
from app.core.crypto import configure_cipher
from app.core.logging import configure_logging, get_logger
from app.db import models as m
from app.db.session import Database, scope_system
from app.repositories import Repo
from app.services.context import utcnow
from app.services.tokens import hash_token, new_elder_token

log = get_logger("seed")


ICONS = {"Су ішу": "water", "Түскі ас": "food", "Серуен": "walk"}


async def seed(db: Database, settings: Settings, *, reset: bool = False, allow_production: bool = False) -> bool:
    if settings.is_production and (reset or not allow_production):
        raise RuntimeError("seed_demo запрещён в production")
    now = utcnow()
    created = False
    async for session in db.session():
        await scope_system(session)
        repo = Repo(session)
        existing = await repo.family_by_code(demo_data.FAMILY_CODE)
        if existing is not None and not existing.demo_mode:
            # код совпал с настоящей семьёй (почти невозможно) — её не трогаем
            log.warning("seed_skipped_real_family")
            continue
        if existing is not None and not reset:
            filled = await _backfill_photos(repo, existing)
            await session.flush()
            log.info("seed_skipped_exists", photos_filled=filled)
            created = False
            continue  # не return: транзакция фиксируется, только когда генератор сессии завершится
        keep_token, keep_chat, keep_tg = None, None, {}
        if existing is not None:
            # Сброс не должен ломать уже настроенное: ссылка на телефоне мамы и привязки Telegram остаются.
            keep_token, keep_chat = existing.elder_token_enc, existing.chat_id
            keep_tg = {r.notify_order: r.telegram_id for r in existing.relatives if r.telegram_id}
            await repo.delete_family(existing.id)
            await session.flush()
            log.info("seed_reset", family_id=existing.id)
        df = demo_data.family()
        token = keep_token or new_elder_token()
        f = m.Family(code=demo_data.FAMILY_CODE, elder_token_hash=hash_token(token), elder_token_enc=token,
                     elder_name=df.elder_name, language=df.language, tz=df.tz, notes=df.notes, demo_mode=True,
                     demo_miss_seconds=settings.demo_miss_seconds, consent_at=now, phone_alerted=False,
                     miss_minutes_urgent=15, miss_minutes_normal=30, offline_minutes=5, chat_id=keep_chat,
                     elder_photo_key=demo_data.ELDER_PHOTO)
        f.relatives = [m.Relative(name=r.name, relation=r.relation, language=r.language, phone=r.phone,
                                  notify_order=r.notify_order, telegram_id=keep_tg.get(r.notify_order))
                       for r in demo_data.relatives()]
        session.add(f)
        await session.flush()
        rel_ids = {i + 1: r.id for i, r in enumerate(f.relatives)}
        today = now.astimezone(df.zone).date()
        task_ids: dict[int, int] = {}
        for t in demo_data.tasks(today):
            icon = "pill" if t.type == "med" else "doctor" if t.type == "meeting" else ICONS.get(t.title, "other")
            # Шаблон напоминателя («…, уақыт болды. Ақ қорап асүйде.»); mp3 сервер создаст при первом показе.
            row = m.Task(family_id=f.id, type=t.type, icon=icon, title=t.title, hint=t.hint, time=t.time,
                         repeat=t.repeat, urgent=t.urgent, active=True,
                         photo_key=demo_data.PILL_PHOTO if t.type == "med" else None,
                         phrase=texts.template_phrase(df.language, df.elder_name, t.title, t.hint),
                         repeat_phrase=texts.template_phrase(df.language, df.elder_name, t.title, repeat=True))
            session.add(row)
            await session.flush()
            task_ids[t.id] = row.id
        events, outages = demo_data.week_events(now)
        for e in events:
            session.add(m.Event(
                family_id=f.id, task_id=task_ids[e.task_id], scheduled_at=e.scheduled_at, status=e.status,
                confirmed_at=e.confirmed_at, confirmed_by=e.confirmed_by, confirmed_by_name=e.confirmed_by_name,
                reminded_count=e.reminded_count, notified=[rel_ids[i] for i in e.notified],
                notified_at=e.notified_at, claimed_by=rel_ids.get(e.claimed_by) if e.claimed_by else None,
                snooze_count=0, play_pending=False))
        for o in outages:
            session.add(m.PhoneOutage(family_id=f.id, started_at=o.start, ended_at=o.end))
        for c in demo_data.CARDS:
            session.add(m.PeopleCard(family_id=f.id, name=c["name"], relation=c["relation"],
                                     phrase=c["phrase_kk"], photo_key=c["photo"], voice_recorded=False))
        await repo.audit(action="family.seed_demo", actor_type="system", family_id=f.id)
        log.info("seed_done", family_id=f.id, events=len(events))
        created = True
    return created


async def _backfill_photos(repo: Repo, f: m.Family) -> int:
    """Демо-семья, созданная до появления фото: проставить картинки, ничего больше не трогая."""
    n = 0
    if f.elder_photo_key is None:
        f.elder_photo_key, n = demo_data.ELDER_PHOTO, n + 1
    for t in await repo.tasks(f.id):
        if t.type == "med" and t.photo_key is None:
            t.photo_key, n = demo_data.PILL_PHOTO, n + 1
    photos = {c["name"]: c["photo"] for c in demo_data.CARDS}
    for c in await repo.cards(f.id):
        if c.photo_key is None and c.name in photos:
            c.photo_key, n = photos[c.name], n + 1
    return n


async def _main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.log_json)
    configure_cipher(settings.encryption_keys)
    db = Database(settings)
    try:
        await seed(db, settings, reset="--reset" in sys.argv)
    finally:
        await db.dispose()


if __name__ == "__main__":
    asyncio.run(_main())
