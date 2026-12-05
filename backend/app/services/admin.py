"""Сводка для администратора: только числа и время, без имён, текстов и телефонов.

Доступ — по списку Telegram id в ADMIN_TELEGRAM_IDS (команда /admin в боте). Telegram id
отправителя проверен: обновления бота принимаются только с секретом webhook.
Каждый просмотр пишется в журнал аудита.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_COUNTS = {
    "families": "SELECT count(*) FROM families",
    "families_new_24h": "SELECT count(*) FROM families WHERE created_at >= :day",
    "relatives": "SELECT count(*) FROM relatives",
    "relatives_telegram": "SELECT count(*) FROM relatives WHERE telegram_id IS NOT NULL",
    "tasks_active": "SELECT count(*) FROM tasks WHERE active",
    "cards": "SELECT count(*) FROM people_cards",
    "drafts_pending": "SELECT count(*) FROM drafts WHERE status = 'pending'",
    "drafts_24h": "SELECT count(*) FROM drafts WHERE created_at >= :day",
    "notifications_pending": "SELECT count(*) FROM notifications WHERE status = 'pending'",
    "notifications_failed": "SELECT count(*) FROM notifications WHERE status = 'failed'",
    "notifications_sent_24h": "SELECT count(*) FROM notifications WHERE sent_at >= :day",
    "updates_24h": "SELECT count(*) FROM processed_updates WHERE received_at >= :day",
    "phones_online": "SELECT count(*) FROM families WHERE last_seen_at >= :five",
}


async def stats(session: AsyncSession, now: datetime) -> dict[str, Any]:
    params = {"day": now - timedelta(days=1), "five": now - timedelta(minutes=5)}
    out: dict[str, Any] = {}
    for key, query in _COUNTS.items():
        out[key] = int((await session.execute(text(query), params)).scalar() or 0)
    rows = (await session.execute(text(
        "SELECT status, count(*) FROM events WHERE scheduled_at >= :day GROUP BY status"), params)).all()
    out["events_24h"] = {str(r[0]): int(r[1]) for r in rows}
    sched = (await session.execute(text(
        "SELECT max(last_success_at) FROM scheduler_state"))).scalar()
    out["scheduler_last_ok"] = sched
    return out


def render(data: dict[str, Any], now: datetime, *, rls: bool, encryption: bool) -> str:
    ev = data["events_24h"]
    ev_line = ", ".join(f"{k}: {v}" for k, v in sorted(ev.items())) or "нет"
    last = data["scheduler_last_ok"]
    sched = f"{int((now - last).total_seconds())} с назад" if last else "ещё не работал"
    return "\n".join([
        "🛠 Админ-сводка (без личных данных)",
        "",
        f"Семьи: {data['families']} (новых за сутки: {data['families_new_24h']})",
        f"Родственники: {data['relatives']}, из них в Telegram: {data['relatives_telegram']}",
        f"Активные задачи: {data['tasks_active']} · карточки «Кто это?»: {data['cards']}",
        f"Телефоны пожилых на связи сейчас: {data['phones_online']}",
        f"Напоминания за сутки: {ev_line}",
        f"Черновики за сутки: {data['drafts_24h']}, ждут подтверждения: {data['drafts_pending']}",
        f"Сообщения: отправлено за сутки {data['notifications_sent_24h']}, в очереди "
        f"{data['notifications_pending']}, с ошибкой {data['notifications_failed']}",
        f"Обновления Telegram за сутки: {data['updates_24h']}",
        f"Планировщик: {sched}",
        "",
        f"Защита: RLS {'включён' if rls else 'ВЫКЛЮЧЕН'} · "
        f"шифрование полей {'включено' if encryption else 'ВЫКЛЮЧЕНО'}",
    ])
