"""Черновики задач от агента-приёмщика: создание из текста/фото/голоса, правка, подтверждение.

Подтверждение идемпотентно: строка черновика блокируется (FOR UPDATE), повторный
confirm (двойной клик, повтор callback от Telegram) не создаёт задачи второй раз.
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Any

from app import schemas as s
from app.agents import intake as ia
from app.agents import schedule as sched
from app.core.errors import AppError, NotFoundError, ServiceUnavailableError
from app.core.logging import get_logger
from app.db import models as m
from app.services import mapping, uploads
from app.services.context import FamilyCtx
from app.services.tasks import _time, voice

log = get_logger("drafts")

_DATA_HEAD = re.compile(r"data:image/[a-z0-9+.-]{1,20};base64")
INTAKE_IMAGES = {"image/jpeg", "image/png", "image/webp"}


class AgentDownError(ServiceUnavailableError):
    code = "agent_unavailable"
    message = "Агент сейчас недоступен. Попробуйте через минуту или добавьте задачу вручную."


def image_data_url(raw: str, max_bytes: int) -> str:
    """Проверить картинку по содержимому и собрать data: URL заново (клиентскому не доверяем)."""
    head, _, b64 = raw.partition(",")
    if not _DATA_HEAD.fullmatch(head) or not b64:
        raise AppError("Нужна картинка в формате data:image/...;base64", code="invalid_image")
    try:
        data = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AppError("Картинка повреждена", code="invalid_image") from exc
    return image_bytes_url(data, max_bytes)


def image_bytes_url(data: bytes, max_bytes: int) -> str:
    found = uploads.validate(data, kind=uploads.Kind.image, max_bytes=max_bytes)
    if found.mime not in INTAKE_IMAGES:
        raise AppError("Поддерживаются JPEG, PNG и WebP", code="invalid_image")
    return f"data:{found.mime};base64,{base64.b64encode(data).decode()}"


def out(d: m.Draft) -> s.DraftOut:
    p: dict[str, Any] = d.parsed or {}
    return s.DraftOut(id=d.id, status=d.status, source_text=d.source_text or "",  # type: ignore[arg-type]
                      tasks=list(p.get("tasks", [])), question=p.get("question", ""),
                      options=list(p.get("options", [])), reply=p.get("reply", ""),
                      reply_lang=p.get("reply_lang", "ru"), first_reminder=d.first_reminder)


async def get(ctx: FamilyCtx, draft_id: int, *, lock: bool = False) -> m.Draft:
    d = await ctx.repo.draft(ctx.family.id, draft_id, lock=lock)
    if d is None:
        raise NotFoundError("Черновик не найден")
    return d


async def create(ctx: FamilyCtx, *, text: str = "", image_url: str | None = None,
                 source: str | None = None) -> m.Draft:
    try:
        draft = await ia.intake(mapping.family(ctx.family), text=text, image_data_url=image_url, now=ctx.now,
                                relative_lang=ctx.relative.language)
    except ia.AgentUnavailable as exc:
        raise AgentDownError() from exc
    d = m.Draft(family_id=ctx.family.id, relative_id=ctx.relative.id, parsed=draft.to_json(), status="pending",
                source_text=(source if source is not None else text)[:4000])
    ctx.session.add(d)
    await ctx.session.flush()
    await ctx.repo.audit(action="draft.create", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="draft", target_id=d.id,
                         meta={"tasks": len(draft.tasks), "image": image_url is not None})
    return d


def _apply_answer_locally(parsed: dict[str, Any], answer: str) -> dict[str, Any]:
    """Без агента: ответ вида «21:00» ставится в задачу, где время под вопросом."""
    ans = answer.strip()
    if re.fullmatch(r"\d{1,2}:\d{2}", ans):
        hh, mm = ans.split(":")
        value = f"{int(hh):02d}:{mm}"
        if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
            for t in parsed.get("tasks", []):
                if "time" in t.get("uncertain", []) or not t.get("time"):
                    t["time"] = value
                    t["uncertain"] = [u for u in t.get("uncertain", []) if u != "time"]
                    break
    parsed["question"], parsed["options"] = "", []
    return parsed


async def patch(ctx: FamilyCtx, draft_id: int, body: s.DraftPatchIn) -> m.Draft:
    d = await get(ctx, draft_id, lock=True)
    if d.status != "pending":
        raise AppError("Черновик уже закрыт", code="draft_closed")
    parsed = dict(d.parsed or {})
    if body.tasks is not None:
        parsed["tasks"] = [{**t.model_dump(), "repeat": t.repeat.as_json()} for t in body.tasks]
    if body.answer:
        try:
            current = ia.Draft.from_json({**parsed, "tasks": [
                {**t, "repeat": dict(t.get("repeat") or {"type": "daily"})} for t in parsed.get("tasks", [])]})
            parsed = (await ia.answer_question(mapping.family(ctx.family), current, body.answer, now=ctx.now)).to_json()
        except (ia.AgentUnavailable, TypeError, ValueError):
            parsed = _apply_answer_locally(parsed, body.answer)
    d.parsed = parsed
    return d


async def confirm(ctx: FamilyCtx, draft_id: int) -> m.Draft:
    d = await get(ctx, draft_id, lock=True)
    if d.status != "pending":
        return d  # идемпотентно: задачи уже созданы
    created: list[m.Task] = []
    for raw in (d.parsed or {}).get("tasks", []):
        if not raw.get("time"):
            continue  # без времени задачу не создаём: родственник уточнит
        task_in = s.DraftTaskIn.model_validate(raw)
        t = m.Task(family_id=ctx.family.id, type=task_in.type, icon=task_in.icon, title=task_in.title[:60] or "—",
                   hint=task_in.hint, time=_time(task_in.time), repeat=task_in.repeat.as_json(),
                   urgent=task_in.urgent, active=True, phrase=task_in.phrase, repeat_phrase=task_in.repeat_phrase)
        ctx.session.add(t)
        created.append(t)
    await ctx.session.flush()
    for t in created:
        await voice(ctx, t, keep_phrase=bool(t.phrase))
    fam = mapping.family(ctx.family)
    times = [x for t in created if (x := sched.next_occurrence(mapping.task(t), fam, ctx.now))]
    d.first_reminder = min(times).isoformat() if times else None
    d.status = "accepted"
    await ctx.repo.audit(action="draft.confirm", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="draft", target_id=d.id, meta={"tasks": len(created)})
    return d


async def reject(ctx: FamilyCtx, draft_id: int) -> m.Draft:
    d = await get(ctx, draft_id, lock=True)
    if d.status == "pending":
        d.status = "rejected"
    return d
