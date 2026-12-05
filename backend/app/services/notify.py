"""Оповещения в Telegram через outbox.

Сообщение пишется в таблицу notifications в той же транзакции, что и изменение события
(пропуск, эскалация, реакция), и отправляется отдельно (`flush`) с ретраями:
сбой Telegram не теряет оповещение и не откатывает статус события, а dedupe_key
не даёт отправить одно и то же дважды при повторном прогоне планировщика.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import watchdog as wd
from app.core.config import Settings
from app.core.logging import get_logger
from app.db import models as m
from app.repositories import Repo
from app.services.telegram import (
    MAX_TEXT,
    Btn,
    Telegram,
    TelegramPermanent,
    TelegramRetryAfter,
    keyboard,
)

log = get_logger("notify")

MAX_ATTEMPTS = 6

# Кнопки watchdog → callback_data бота. Формат: e:<действие>:<event_id>.
CALLBACK = {"ill_call": "ill_call", "already_done": "done", "snooze": "snooze"}


def miniapp_link(settings: Settings, start_param: str | None = None) -> str | None:
    if not settings.bot_username:
        return None
    # Без короткого имени — ссылка на главное Mini App бота (BotFather → Configure Mini App):
    # t.me/<bot>?startapp=... тоже открывает приложение с start_param.
    url = (f"https://t.me/{settings.bot_username}/{settings.miniapp_short_name}" if settings.miniapp_short_name
           else f"https://t.me/{settings.bot_username}")
    if start_param:
        return f"{url}?startapp={start_param}"
    return url if settings.miniapp_short_name else f"{url}?startapp"


def buttons_json(buttons: list[wd.Button], event_id: int | None, settings: Settings) -> list[dict[str, Any]]:
    """Кнопки хранятся в outbox как JSON рядов клавиатуры (один ряд на кнопку)."""
    rows: list[dict[str, Any]] = []
    for b in buttons:
        if b.kind == "open":
            url = miniapp_link(settings, b.start_param)
            if url:
                rows.append(Btn(b.text, url=url).as_json())
        elif event_id is not None:
            rows.append(Btn(b.text, callback_data=f"e:{CALLBACK[b.kind]}:{event_id}").as_json())
    return rows


async def enqueue_action(repo: Repo, family: m.Family, n: wd.Notify, settings: Settings, *, key: str) -> bool:
    if n.telegram_id is None:
        return False
    return await repo.enqueue(family_id=family.id, dedupe_key=key, chat_id=n.telegram_id, kind=n.kind,
                              text=n.text, relative_id=n.relative_id, event_id=n.event_id,
                              buttons=buttons_json(n.buttons, n.event_id, settings))


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(600, 10 * 2 ** attempts))


async def _deliver(repo: Repo, tg: Telegram, n: m.Notification) -> int | None:
    markup = {"inline_keyboard": [[b] for b in n.buttons]} if n.buttons else None
    if n.kind == "reaction" and n.event_id is not None:
        # Реакция дописывается в исходное сообщение о пропуске и снимает с него кнопки.
        orig = await repo.sent_alert(n.event_id, n.chat_id)
        if orig is not None and orig.message_id is not None:
            combined = f"{orig.text}\n\n{n.text}"[:MAX_TEXT]
            try:
                await tg.call("editMessageText", {"chat_id": n.chat_id, "message_id": orig.message_id,
                                                   "text": combined, "reply_markup": {"inline_keyboard": []}})
                orig.text = combined
                return orig.message_id
            except TelegramPermanent:
                pass  # сообщение удалено или слишком старое: отправим отдельным
    payload: dict[str, Any] = {"chat_id": n.chat_id, "text": n.text[:MAX_TEXT], "link_preview_options":
                               {"is_disabled": True}}
    if markup:
        payload["reply_markup"] = markup
    result = await tg.call("sendMessage", payload)
    return int(result["message_id"]) if isinstance(result, dict) and "message_id" in result else None


async def flush(session: AsyncSession, tg: Telegram, now: datetime, limit: int = 30) -> int:
    """Отправить подошедшие сообщения. Возвращает число отправленных."""
    repo = Repo(session)
    sent = 0
    for n in await repo.due_notifications(now, limit):
        n.attempts += 1
        try:
            n.message_id = await _deliver(repo, tg, n)
        except TelegramRetryAfter as exc:
            n.next_attempt_at = now + timedelta(seconds=exc.retry_after)
            log.info("notify_rate_limited", retry_after=exc.retry_after)
            continue
        except TelegramPermanent:
            n.status = "failed"
            log.warning("notify_failed_permanent", kind=n.kind, notification_id=n.id)
            continue
        except Exception as exc:  # noqa: BLE001 — сеть, 5xx: ретрай с экспоненциальной паузой
            if n.attempts >= MAX_ATTEMPTS:
                n.status = "failed"
                log.error("notify_failed", kind=n.kind, notification_id=n.id, error=type(exc).__name__)
            else:
                n.next_attempt_at = now + _backoff(n.attempts)
            continue
        n.status = "sent"
        n.sent_at = now
        sent += 1
    return sent


def keyboard_json(rows: list[list[Btn]]) -> dict[str, Any]:
    return keyboard(rows)
