"""«О себе»: альбомы и заметки о жизни близкого.

Родственники добавляют фото с подписью или просто заметку («Работала учительницей в Шымкенте»),
группируя их в альбомы. Близкий листает их на своём экране; заметка звучит голосом семьи.
"""

from __future__ import annotations

from app import schemas as s
from app.core.errors import NotFoundError
from app.db import models as m
from app.services.context import FamilyCtx
from app.services.media import key_from_url, media_family_id
from app.services.tts import synthesize_to_media


async def _get(ctx: FamilyCtx, memory_id: int) -> m.Memory:
    row = await ctx.repo.memory(ctx.family.id, memory_id)
    if row is None:
        raise NotFoundError("Запись не найдена")
    return row


def spoken(row: m.Memory) -> str:
    """Что звучит у близкого: заголовок, год и текст одной фразой."""
    head = " ".join(x for x in (row.title.strip(), str(row.year) if row.year else "") if x)
    return ". ".join(x for x in (head, row.text.strip()) if x)[:1000]


async def speak(ctx: FamilyCtx, row: m.Memory) -> None:
    text = spoken(row)
    if not text:
        return
    token = media_family_id.set(ctx.family.id)
    try:
        key = await synthesize_to_media(text, ctx.family.language, timeout=15, voice=ctx.family.voice)
    finally:
        media_family_id.reset(token)
    if key is not None:
        old, row.audio_key = row.audio_key, key
        await ctx.media.delete(old)


async def _views(ctx: FamilyCtx, rows: list[m.Memory]) -> list[s.MemoryOut]:
    names = {r.id: r.name for r in await ctx.repo.relatives(ctx.family.id)}
    return [await ctx.views.memory(row, names.get(row.relative_id) if row.relative_id else None) for row in rows]


async def list_(ctx: FamilyCtx) -> list[s.MemoryOut]:
    return await _views(ctx, await ctx.repo.memories(ctx.family.id))


async def create(ctx: FamilyCtx, body: s.MemoryIn) -> s.MemoryOut:
    row = m.Memory(family_id=ctx.family.id, relative_id=ctx.relative.id, album=body.album, title=body.title,
                   text=body.text, year=body.year, photo_key=key_from_url(body.photo_url, ctx.family.id))
    ctx.session.add(row)
    await ctx.session.flush()
    await speak(ctx, row)
    await ctx.repo.audit(action="memory.create", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="memory", target_id=row.id)
    return (await _views(ctx, [row]))[0]


async def patch(ctx: FamilyCtx, memory_id: int, body: s.MemoryPatchIn) -> s.MemoryOut:
    row = await _get(ctx, memory_id)
    data = body.model_dump(exclude_unset=True)
    if "photo_url" in data:
        key = key_from_url(data.pop("photo_url"), ctx.family.id)
        if key != row.photo_key:
            old, row.photo_key = row.photo_key, key
            await ctx.media.delete(old)
    before = spoken(row)
    if "year" in data:
        row.year = data.pop("year")
    for k, v in data.items():
        if v is not None:
            setattr(row, k, v)
    if spoken(row) != before or row.audio_key is None:
        await speak(ctx, row)
    return (await _views(ctx, [row]))[0]


async def delete(ctx: FamilyCtx, memory_id: int) -> None:
    row = await _get(ctx, memory_id)
    keys = (row.photo_key, row.audio_key)
    await ctx.session.delete(row)
    await ctx.media.delete(*keys)
    await ctx.repo.audit(action="memory.delete", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="memory", target_id=memory_id)
