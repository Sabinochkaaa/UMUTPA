"""Планировщик: события по расписанию, повторы, пропуски, эскалация, контроль связи,
вечерний отчёт и отправка outbox.

- Ровно один исполнитель: `pg_try_advisory_lock` на отдельном соединении через
  DIRECT_DATABASE_URL (session pooler — advisory lock живёт в сессии, transaction pooler
  его потерял бы). Второй инстанс при деплое ждёт, пока первый не отпустит блокировку.
- Догоняние после простоя: слоты берутся от последнего успешного прогона (не дальше 2 часов),
  вставка INSERT … ON CONFLICT DO NOTHING — повторный прогон не создаёт дублей.
- Heartbeat в scheduler_state: /health/scheduler отдаёт 503, если прогона не было > 3 минут.
- Каждая семья обрабатывается в своей транзакции: ошибка в одной не останавливает остальные.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, time, timedelta
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.agents import schedule as sched
from app.agents import watchdog as wd
from app.core.config import Settings
from app.core.logging import get_logger
from app.db import models as m
from app.db.session import Database, create_engine, scope_system
from app.repositories import Repo
from app.services import care, elder_mail, mapping, notify, reports
from app.services.mailer import Mailer
from app.services.telegram import Telegram

log = get_logger("scheduler")

LOCK_KEY = 727002
HEARTBEAT = "tick"
MAX_CATCHUP = timedelta(hours=2)
OPEN_LOOKBACK = timedelta(hours=3)
EVENING = time(21, 30)
STALE_AFTER = timedelta(minutes=3)


async def tick_family(repo: Repo, f: m.Family, now: datetime, since: datetime, settings: Settings) -> dict[str, int]:
    stats = {"created": 0, "actions": 0}
    await care.sync_prescriptions(repo, f, now)  # курс лекарства начался или закончился
    fam = mapping.family(f)
    tasks = await repo.tasks(f.id, active_only=True)
    for t, at in sched.slots_between([mapping.task(x) for x in tasks], fam, since, now + timedelta(seconds=1)):
        if await repo.insert_event_if_absent(f.id, t.id, at) is not None:
            stats["created"] += 1

    open_rows = await repo.open_events(f.id, now - OPEN_LOOKBACK, lock=True)
    by_id = {e.id: e for e in open_rows}
    all_tasks = {t.id: t for t in await repo.tasks(f.id)}
    rels = [mapping.relative(r) for r in f.relatives]
    actions = wd.check(fam, [mapping.task(t) for t in all_tasks.values()], [mapping.event(e) for e in open_rows],
                       rels, now, phone_alerted=f.phone_alerted)
    chain = [r for r in rels if r.telegram_id or r.email]
    await elder_mail.enqueue_reminders(repo, settings, f, open_rows, now)
    for a in actions:
        stats["actions"] += 1
        if isinstance(a, wd.RemindAgain):
            e = by_id[a.event_id]
            if e.status == "snoozed":
                # новый раунд: повторы считаются заново, а при новом пропуске семья узнаёт снова
                e.round_base = e.reminded_count
                e.notified, e.notified_at, e.claimed_by = [], None, None
            e.status, e.reminded_count = "reminded", e.reminded_count + 1
            e.last_reminded_at, e.play_pending = now, True
        elif isinstance(a, wd.MarkMissed):
            e = by_id[a.event_id]
            e.status, e.phone_online = "missed", wd.phone_online(fam, now)
            if not chain:
                # Некого оповестить в Telegram: хотя бы в семейный чат, и громко в логах.
                log.warning("missed_without_recipients", family_id=f.id, event_id=e.id)
                if f.chat_id is not None:
                    lang = "kk" if f.language == "kk" else "ru"
                    await repo.enqueue(family_id=f.id, dedupe_key=f"missed:{e.id}:chat", chat_id=f.chat_id,
                                       kind="missed", event_id=e.id,
                                       text=wd.missed_text(fam, mapping.task(e.task), mapping.event(e), lang, now))
        elif isinstance(a, wd.Notify):
            if a.kind in ("offline", "online"):
                seen = int(f.last_seen_at.timestamp()) if f.last_seen_at else 0
                key = f"{a.kind}:{f.id}:{seen}:{a.relative_id}"
            else:
                # раунд события в ключе: пропуск после «Отложить» — новое сообщение, а не дубль первого
                ev_row = by_id.get(a.event_id) if a.event_id is not None else None
                rnd = int((ev_row.snoozed_until or ev_row.scheduled_at).timestamp()) if ev_row is not None else 0
                key = f"{a.kind}:{a.event_id}:{rnd}:{a.relative_id}"
            await notify.enqueue_action(repo, f, a, settings, key=key)
        elif isinstance(a, wd.SetNotified):
            e = by_id[a.event_id]
            e.notified = [*(e.notified or []), a.relative_id]
            e.notified_at = now
        elif isinstance(a, wd.SetPhoneAlert):
            f.phone_alerted = a.alerted
            if a.alerted:
                repo.s.add(m.PhoneOutage(family_id=f.id, started_at=f.last_seen_at or now))
            else:
                outage = await repo.open_outage(f.id)
                if outage is not None:
                    outage.ended_at = f.last_seen_at or now
    return stats


async def evening_report(repo: Repo, f: m.Family, now: datetime, settings: Settings) -> int:
    local = now.astimezone(mapping.family(f).zone)
    if local.time() < EVENING:
        return 0
    suffix = local.date().isoformat()
    probe = next((r for r in f.relatives if r.telegram_id or r.email), None)
    if probe is None or await repo.notification_exists(f"report:{f.id}:day:{suffix}:{probe.id}"):
        return 0
    return await reports.enqueue(repo, f, "day", now, settings, key_suffix=suffix)


class Scheduler:
    def __init__(self, settings: Settings, db: Database, telegram: Telegram | None,
                 clock: Callable[[], datetime], mailer: Mailer | None = None) -> None:
        self.settings = settings
        self.db = db
        self.telegram = telegram
        self.mailer = mailer
        self.clock = clock
        self._lock_engine: AsyncEngine | None = None
        self._lock_conn: AsyncConnection | None = None
        self._aps: AsyncIOScheduler | None = None
        self._running = asyncio.Lock()

    # ---------------------------------------------------------------- лидерство

    async def _ensure_leader(self) -> bool:
        if self._lock_conn is not None:
            try:
                await self._lock_conn.execute(text("SELECT 1"))
                return True
            except Exception:  # noqa: BLE001
                log.warning("scheduler_lock_lost")
                await self._drop_lock()
        if self._lock_engine is None:
            self._lock_engine = create_engine(self.settings, url=self.settings.migrations_database_url)
        conn = await self._lock_engine.connect()
        got = (await conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_KEY})).scalar()
        await conn.commit()
        if got:
            self._lock_conn = conn
            log.info("scheduler_leader_acquired")
            return True
        await conn.close()
        return False

    async def _drop_lock(self) -> None:
        if self._lock_conn is not None:
            try:
                await self._lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})
                await self._lock_conn.commit()
            except Exception:  # noqa: BLE001 — соединение уже мёртвое — сервер снял блокировку сам
                log.info("scheduler_unlock_skipped")
            try:
                await self._lock_conn.close()
            except Exception:  # noqa: BLE001
                log.info("scheduler_close_skipped")
            self._lock_conn = None

    # ---------------------------------------------------------------- прогон

    async def run_once(self) -> dict[str, Any]:
        """Один прогон по всем семьям. Публичный — для тестов и ручного запуска."""
        now = self.clock()
        totals = {"families": 0, "created": 0, "actions": 0, "reports": 0, "failed": 0, "sent": 0}
        async for session in self.db.session():
            await scope_system(session)
            state = await Repo(session).scheduler_state(HEARTBEAT)
            family_ids = await Repo(session).all_family_ids()
        last_ok = state.last_success_at if state and state.last_success_at else None
        since = max(last_ok - timedelta(minutes=1), now - MAX_CATCHUP) if last_ok else now - timedelta(minutes=10)
        for fid in family_ids:
            try:
                async for session in self.db.session():
                    await scope_system(session)
                    repo = Repo(session)
                    f = await repo.family(fid)
                    if f is None:
                        continue
                    stats = await tick_family(repo, f, now, since, self.settings)
                    totals["reports"] += await evening_report(repo, f, now, self.settings)
                    totals["created"] += stats["created"]
                    totals["actions"] += stats["actions"]
                    totals["families"] += 1
            except Exception as exc:  # noqa: BLE001
                totals["failed"] += 1
                log.error("scheduler_family_failed", family_id=fid, error=type(exc).__name__)
        if self.telegram is not None or self.mailer is not None:
            async for session in self.db.session():
                await scope_system(session)
                totals["sent"] = await notify.flush(session, self.telegram, now, mailer=self.mailer,
                                                    app_url=str(self.settings.public_base_url).rstrip("/") + "/app")
        async for session in self.db.session():
            await scope_system(session)
            await Repo(session).heartbeat(HEARTBEAT, now=now, ok=totals["failed"] == 0,
                                          error=f"{totals['failed']} families failed" if totals["failed"] else None)
            if now.minute == 0 and now.second < self.settings.scheduler_interval_seconds:
                await Repo(session).prune_processed_updates(now - timedelta(days=2))
        if totals["created"] or totals["actions"] or totals["sent"] or totals["failed"]:
            log.info("scheduler_tick", **totals)
        return totals

    async def _job(self) -> None:
        if self._running.locked():
            return
        async with self._running:
            try:
                if not await self._ensure_leader():
                    return
                await self.run_once()
            except Exception as exc:  # noqa: BLE001
                log.error("scheduler_tick_failed", error=type(exc).__name__)

    def start(self) -> None:
        self._aps = AsyncIOScheduler(timezone="UTC")
        self._aps.add_job(self._job, "interval", seconds=self.settings.scheduler_interval_seconds,
                          max_instances=1, coalesce=True, next_run_time=self.clock())
        self._aps.start()
        log.info("scheduler_started", interval=self.settings.scheduler_interval_seconds)

    async def stop(self) -> None:
        if self._aps is not None:
            self._aps.shutdown(wait=False)
        async with self._running:  # дождаться текущего прогона
            await self._drop_lock()
        if self._lock_engine is not None:
            await self._lock_engine.dispose()


async def scheduler_health(db: Database, now: datetime) -> dict[str, Any]:
    async for session in db.session():
        await scope_system(session)
        state = await Repo(session).scheduler_state(HEARTBEAT)
    last = state.last_success_at if state else None
    stale = last is None or now - last > STALE_AFTER
    return {"status": "stale" if stale else "ok", "last_success_at": last.isoformat() if last else None,
            "last_run_at": state.last_run_at.isoformat() if state and state.last_run_at else None,
            "runs": state.runs if state else 0, "last_error": state.last_error if state else None}
