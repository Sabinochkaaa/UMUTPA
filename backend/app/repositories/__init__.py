"""Доступ к БД. Только параметризованные запросы ORM/Core.

Правило изоляции: любой метод, читающий или меняющий данные семьи, принимает family_id
и фильтрует по нему. Идентификатор объекта из URL без family_id не используется никогда —
так запрос к чужой задаче/событию/карточке возвращает 404 (защита от IDOR).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models as m


class Repo:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    # ---------------------------------------------------------------- семьи и родственники

    async def family(self, family_id: int, *, lock: bool = False) -> m.Family | None:
        q = select(m.Family).where(m.Family.id == family_id)
        if lock:
            q = q.with_for_update()
        return (await self.s.execute(q)).scalar_one_or_none()

    async def family_by_code(self, code: str) -> m.Family | None:
        return (await self.s.execute(select(m.Family).where(m.Family.code == code))).scalar_one_or_none()

    async def family_by_token_hash(self, token_hash: str) -> m.Family | None:
        q = select(m.Family).where(m.Family.elder_token_hash == token_hash)
        return (await self.s.execute(q)).scalar_one_or_none()

    async def code_exists(self, code: str) -> bool:
        return (await self.s.execute(select(m.Family.id).where(m.Family.code == code))).first() is not None

    async def all_family_ids(self) -> list[int]:
        return list((await self.s.execute(select(m.Family.id).order_by(m.Family.id))).scalars())

    async def relative(self, family_id: int, relative_id: int) -> m.Relative | None:
        q = select(m.Relative).where(m.Relative.id == relative_id, m.Relative.family_id == family_id)
        return (await self.s.execute(q)).scalar_one_or_none()

    async def relative_by_email_hash(self, email_hash: str) -> m.Relative | None:
        q = select(m.Relative).where(m.Relative.email_hash == email_hash)
        return (await self.s.execute(q)).scalar_one_or_none()

    async def relative_by_id(self, relative_id: int) -> m.Relative | None:
        return await self.s.get(m.Relative, relative_id)

    async def relative_by_telegram(self, telegram_id: int) -> m.Relative | None:
        q = select(m.Relative).where(m.Relative.telegram_id == telegram_id)
        return (await self.s.execute(q)).scalar_one_or_none()

    async def relatives(self, family_id: int) -> list[m.Relative]:
        q = select(m.Relative).where(m.Relative.family_id == family_id).order_by(m.Relative.notify_order, m.Relative.id)
        return list((await self.s.execute(q)).scalars())

    # ---------------------------------------------------------------- задачи

    async def tasks(self, family_id: int, *, active_only: bool = False) -> list[m.Task]:
        q = select(m.Task).where(m.Task.family_id == family_id)
        if active_only:
            q = q.where(m.Task.active.is_(True))
        return list((await self.s.execute(q.order_by(m.Task.time, m.Task.id))).scalars())

    async def task(self, family_id: int, task_id: int) -> m.Task | None:
        q = select(m.Task).where(m.Task.id == task_id, m.Task.family_id == family_id)
        return (await self.s.execute(q)).scalar_one_or_none()

    # ---------------------------------------------------------------- события

    async def event(self, family_id: int, event_id: int, *, lock: bool = False) -> m.Event | None:
        q = select(m.Event).where(m.Event.id == event_id, m.Event.family_id == family_id)
        if lock:
            q = q.with_for_update(of=m.Event)
        return (await self.s.execute(q)).scalar_one_or_none()

    async def events_between(self, family_id: int, start: datetime, end: datetime) -> list[m.Event]:
        q = (select(m.Event).where(m.Event.family_id == family_id, m.Event.scheduled_at >= start,
                                   m.Event.scheduled_at < end).order_by(m.Event.scheduled_at, m.Event.id))
        return list((await self.s.execute(q)).scalars())

    async def open_events(self, family_id: int, since: datetime, *, lock: bool = False) -> list[m.Event]:
        q = select(m.Event).where(
            m.Event.family_id == family_id,
            m.Event.status.in_(("pending", "reminded", "snoozed", "missed")),
            m.Event.scheduled_at >= since,
        ).order_by(m.Event.scheduled_at, m.Event.id)
        if lock:
            q = q.with_for_update(of=m.Event, skip_locked=True)
        return list((await self.s.execute(q)).scalars())

    async def insert_event_if_absent(self, family_id: int, task_id: int, scheduled_at: datetime,
                                     **values: Any) -> int | None:
        """INSERT … ON CONFLICT (task_id, scheduled_at) DO NOTHING — повторный прогон не создаёт дублей."""
        stmt = (insert(m.Event)
                .values(family_id=family_id, task_id=task_id, scheduled_at=scheduled_at, status="pending",
                        reminded_count=0, snooze_count=0, play_pending=False, notified=[], **values)
                .on_conflict_do_nothing(constraint="uq_events_task_slot")
                .returning(m.Event.id))
        return (await self.s.execute(stmt)).scalar_one_or_none()

    # ---------------------------------------------------------------- карточки, черновики

    async def cards(self, family_id: int) -> list[m.PeopleCard]:
        q = select(m.PeopleCard).where(m.PeopleCard.family_id == family_id).order_by(m.PeopleCard.id)
        return list((await self.s.execute(q)).scalars())

    async def memories(self, family_id: int) -> list[m.Memory]:
        q = select(m.Memory).where(m.Memory.family_id == family_id).order_by(m.Memory.id)
        return list((await self.s.execute(q)).scalars())

    async def memory(self, family_id: int, memory_id: int) -> m.Memory | None:
        q = select(m.Memory).where(m.Memory.id == memory_id, m.Memory.family_id == family_id)
        return (await self.s.execute(q)).scalar_one_or_none()

    async def card(self, family_id: int, card_id: int) -> m.PeopleCard | None:
        q = select(m.PeopleCard).where(m.PeopleCard.id == card_id, m.PeopleCard.family_id == family_id)
        return (await self.s.execute(q)).scalar_one_or_none()

    async def draft(self, family_id: int, draft_id: int, *, lock: bool = False) -> m.Draft | None:
        q = select(m.Draft).where(m.Draft.id == draft_id, m.Draft.family_id == family_id)
        if lock:
            q = q.with_for_update()
        return (await self.s.execute(q)).scalar_one_or_none()

    # ---------------------------------------------------------------- связь, outbox, служебное

    async def open_outage(self, family_id: int) -> m.PhoneOutage | None:
        q = (select(m.PhoneOutage).where(m.PhoneOutage.family_id == family_id, m.PhoneOutage.ended_at.is_(None))
             .order_by(m.PhoneOutage.started_at.desc()).limit(1))
        return (await self.s.execute(q)).scalar_one_or_none()

    async def outages_since(self, family_id: int, since: datetime) -> list[m.PhoneOutage]:
        q = select(m.PhoneOutage).where(m.PhoneOutage.family_id == family_id, m.PhoneOutage.started_at >= since)
        return list((await self.s.execute(q)).scalars())

    async def enqueue(self, *, family_id: int, dedupe_key: str, chat_id: int | None, kind: str, text: str,
                      relative_id: int | None = None, event_id: int | None = None,
                      buttons: list[dict[str, Any]] | None = None, channel: str = "tg") -> bool:
        stmt = (insert(m.Notification)
                .values(family_id=family_id, dedupe_key=dedupe_key[:120], chat_id=chat_id, kind=kind, channel=channel,
                        text=text, relative_id=relative_id,
                        event_id=event_id, buttons=buttons or [], status="pending", attempts=0)
                .on_conflict_do_nothing(index_elements=["dedupe_key"]).returning(m.Notification.id))
        return (await self.s.execute(stmt)).scalar_one_or_none() is not None

    async def due_notifications(self, now: datetime, limit: int = 50) -> list[m.Notification]:
        q = (select(m.Notification).where(m.Notification.status == "pending", m.Notification.next_attempt_at <= now)
             .order_by(m.Notification.id).limit(limit).with_for_update(skip_locked=True))
        return list((await self.s.execute(q)).scalars())

    async def mark_update_processed(self, update_id: int) -> bool:
        """True — обновление новое; False — уже обрабатывали (повтор от Telegram)."""
        stmt = (insert(m.ProcessedUpdate).values(update_id=update_id)
                .on_conflict_do_nothing(index_elements=["update_id"]).returning(m.ProcessedUpdate.update_id))
        return (await self.s.execute(stmt)).scalar_one_or_none() is not None

    async def prune_processed_updates(self, before: datetime) -> None:
        await self.s.execute(delete(m.ProcessedUpdate).where(m.ProcessedUpdate.received_at < before))

    async def audit(self, *, action: str, actor_type: str, actor_id: int | None = None, family_id: int | None = None,
                    target_type: str | None = None, target_id: int | None = None,
                    meta: dict[str, Any] | None = None) -> None:
        self.s.add(m.AuditLog(action=action, actor_type=actor_type, actor_id=actor_id, family_id=family_id,
                              target_type=target_type, target_id=target_id, meta=meta or {}))

    async def heartbeat(self, name: str, *, now: datetime, ok: bool, error: str | None = None) -> None:
        values: dict[str, Any] = {"last_run_at": now}
        if ok:
            values["last_success_at"] = now
            values["last_error"] = None
        else:
            values["last_error"] = (error or "")[:200]
        stmt = insert(m.SchedulerState).values(name=name, runs=1, **values).on_conflict_do_update(
            index_elements=["name"], set_={**values, "runs": m.SchedulerState.runs + 1})
        await self.s.execute(stmt)

    async def scheduler_state(self, name: str) -> m.SchedulerState | None:
        return await self.s.get(m.SchedulerState, name)

    async def delete_family(self, family_id: int) -> None:
        await self.s.execute(delete(m.Family).where(m.Family.id == family_id))

    async def unlink_telegram(self, family_id: int, relative_id: int) -> None:
        await self.s.execute(update(m.Relative).where(m.Relative.id == relative_id, m.Relative.family_id == family_id)
                             .values(telegram_id=None))

    # ---------------------------------------------------------------- дополнительные выборки

    async def notification_exists(self, dedupe_key: str) -> bool:
        q = select(m.Notification.id).where(m.Notification.dedupe_key == dedupe_key[:120])
        return (await self.s.execute(q)).first() is not None

    async def sent_alert(self, event_id: int, chat_id: int) -> m.Notification | None:
        """Последнее отправленное сообщение о пропуске этого события в этот чат (для дописывания реакции)."""
        q = (select(m.Notification)
             .where(m.Notification.event_id == event_id, m.Notification.chat_id == chat_id,
                    m.Notification.kind.in_(("missed", "escalated")), m.Notification.status == "sent",
                    m.Notification.message_id.is_not(None))
             .order_by(m.Notification.id.desc()).limit(1).with_for_update(skip_locked=True))
        return (await self.s.execute(q)).scalar_one_or_none()

    async def events_for_task_since(self, family_id: int, task_id: int, since: datetime) -> list[m.Event]:
        q = (select(m.Event).where(m.Event.family_id == family_id, m.Event.task_id == task_id,
                                   m.Event.scheduled_at >= since).order_by(m.Event.scheduled_at))
        return list((await self.s.execute(q)).scalars())

    async def drafts_pending_for(self, family_id: int, relative_id: int) -> list[m.Draft]:
        q = (select(m.Draft).where(m.Draft.family_id == family_id, m.Draft.relative_id == relative_id,
                                   m.Draft.status == "pending").order_by(m.Draft.id.desc()))
        return list((await self.s.execute(q)).scalars())

    async def card_by_name(self, family_id: int, name: str) -> m.PeopleCard | None:
        q = (select(m.PeopleCard).where(m.PeopleCard.family_id == family_id)
             .where(m.PeopleCard.name.ilike(name.replace("%", r"\%").replace("_", r"\_")))
             .order_by(m.PeopleCard.id).limit(1))
        return (await self.s.execute(q)).scalar_one_or_none()

    async def audit_for_family(self, family_id: int, limit: int = 1000) -> list[m.AuditLog]:
        q = (select(m.AuditLog).where(m.AuditLog.family_id == family_id)
             .order_by(m.AuditLog.created_at.desc()).limit(limit))
        return list((await self.s.execute(q)).scalars())

    async def all_events(self, family_id: int) -> list[m.Event]:
        q = select(m.Event).where(m.Event.family_id == family_id).order_by(m.Event.scheduled_at)
        return list((await self.s.execute(q)).scalars())

    async def all_drafts(self, family_id: int) -> list[m.Draft]:
        q = select(m.Draft).where(m.Draft.family_id == family_id).order_by(m.Draft.id)
        return list((await self.s.execute(q)).scalars())

    async def media_keys(self, family_id: int) -> list[str]:
        """Все ключи файлов семьи: для удаления из Storage вместе с семьёй."""
        keys: list[str | None] = []
        f = await self.family(family_id)
        if f is not None:
            keys.append(f.elder_photo_key)
        for t in await self.tasks(family_id):
            keys += [t.photo_key, t.audio_key, t.repeat_audio_key]
        for c in await self.cards(family_id):
            keys += [c.photo_key, c.audio_key, c.video_key]
        for x in await self.memories(family_id):
            keys += [x.photo_key, x.audio_key]
        q = select(m.MedFile.file_key).where(m.MedFile.family_id == family_id)  # анализы и заключения
        keys += list((await self.s.execute(q)).scalars())
        return [k for k in keys if k]
