"""Карточки «Кто это?»: фото, фраза, голос родственника."""

from __future__ import annotations

from fastapi import UploadFile

from app import schemas as s
from app.agents import reminder
from app.agents.texts import card_phrase_template
from app.core.errors import NotFoundError, ServiceUnavailableError
from app.db import models as m
from app.services import uploads
from app.services.context import FamilyCtx
from app.services.media import key_from_url, media_family_id
from app.services.tts import synthesize_to_media


async def get(ctx: FamilyCtx, card_id: int) -> m.PeopleCard:
    c = await ctx.repo.card(ctx.family.id, card_id)
    if c is None:
        raise NotFoundError("Карточка не найдена")
    return c


async def speak(ctx: FamilyCtx, c: m.PeopleCard) -> None:
    """Карточка без записанного голоса звучит озвучкой фразы. Записанный голос не трогаем."""
    if c.voice_recorded or not c.phrase:
        return
    token = media_family_id.set(ctx.family.id)
    try:
        key = await synthesize_to_media(c.phrase, ctx.family.language, timeout=15, voice=ctx.family.voice)
    finally:
        media_family_id.reset(token)
    if key is not None:
        old, c.audio_key = c.audio_key, key
        await ctx.media.delete(old)


async def list_(ctx: FamilyCtx) -> list[s.CardOut]:
    return [await ctx.views.card(c) for c in await ctx.repo.cards(ctx.family.id)]


async def create(ctx: FamilyCtx, body: s.CardIn) -> s.CardOut:
    c = m.PeopleCard(family_id=ctx.family.id, name=body.name, relation=body.relation, phrase=body.phrase,
                     photo_key=key_from_url(body.photo_url, ctx.family.id), voice_recorded=False)
    ctx.session.add(c)
    await ctx.session.flush()
    await speak(ctx, c)
    await ctx.repo.audit(action="card.create", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="card", target_id=c.id)
    return await ctx.views.card(c)


async def mine(ctx: FamilyCtx) -> m.PeopleCard:
    """Своя карточка родственника для кружка. Нет своей — забираем карточку с тем же именем,
    которую мог завести кто-то из семьи, иначе создаём новую с фразой по шаблону."""
    me = ctx.relative
    rows = await ctx.repo.cards(ctx.family.id)
    own = next((c for c in rows if c.relative_id == me.id), None)
    if own is not None:
        return own
    first = me.name.split()[0].casefold() if me.name.split() else ""
    same = next((c for c in rows if c.relative_id is None and c.name.split()
                 and c.name.split()[0].casefold() == first), None)
    if same is not None:
        same.relative_id = me.id
        return same
    c = m.PeopleCard(family_id=ctx.family.id, name=me.name[:60], relation=me.relation[:40], voice_recorded=False,
                     phrase=card_phrase_template(me.name, me.relation, None, ctx.family.language)[:200],
                     relative_id=me.id)
    ctx.session.add(c)
    await ctx.session.flush()
    await speak(ctx, c)
    await ctx.repo.audit(action="card.create", actor_type="relative", actor_id=me.id,
                         family_id=ctx.family.id, target_type="card", target_id=c.id, meta={"own": True})
    return c


async def my_card(ctx: FamilyCtx) -> s.CardOut:
    return await ctx.views.card(await mine(ctx))


async def patch(ctx: FamilyCtx, card_id: int, body: s.CardPatchIn) -> s.CardOut:
    c = await get(ctx, card_id)
    data = body.model_dump(exclude_unset=True)
    if "photo_url" in data:
        new_key = key_from_url(data.pop("photo_url"), ctx.family.id)
        if new_key != c.photo_key:
            old, c.photo_key = c.photo_key, new_key
            await ctx.media.delete(old)
    old_phrase = c.phrase
    for k, v in data.items():
        if v is not None:
            setattr(c, k, v)
    if c.phrase != old_phrase or c.audio_key is None:
        await speak(ctx, c)
    return await ctx.views.card(c)


async def delete(ctx: FamilyCtx, card_id: int) -> None:
    c = await get(ctx, card_id)
    keys = (c.photo_key, c.audio_key, c.video_key)
    await ctx.session.delete(c)
    await ctx.media.delete(*keys)
    await ctx.repo.audit(action="card.delete", actor_type="relative", actor_id=ctx.relative.id,
                         family_id=ctx.family.id, target_type="card", target_id=card_id)


async def set_voice(ctx: FamilyCtx, c: m.PeopleCard, data: bytes) -> s.CardOut:
    found = uploads.validate(data, kind=uploads.Kind.audio, max_bytes=ctx.settings.max_upload_bytes)
    old = c.audio_key
    c.audio_key = await ctx.media.put(ctx.family.id, "voice", data, found.mime, found.ext)
    c.voice_recorded = True
    await ctx.media.delete(old)
    return await ctx.views.card(c)


async def set_video(ctx: FamilyCtx, c: m.PeopleCard, data: bytes) -> s.CardOut:
    """Видео-кружок родственника: новый заменяет старый."""
    found = uploads.validate(data, kind=uploads.Kind.video, max_bytes=ctx.settings.max_upload_bytes)
    old = c.video_key
    c.video_key = await ctx.media.put(ctx.family.id, "video", data, found.mime, found.ext)
    await ctx.media.delete(old)
    await ctx.repo.audit(action="card.video", actor_type="relative", actor_id=ctx.me.id if ctx.me else None,
                         family_id=ctx.family.id, target_type="card", target_id=c.id)
    return await ctx.views.card(c)


async def video(ctx: FamilyCtx, card_id: int, file: UploadFile) -> s.CardOut:
    c = await get(ctx, card_id)
    return await set_video(ctx, c, await file.read(ctx.settings.max_upload_bytes + 1))


async def drop_video(ctx: FamilyCtx, card_id: int) -> s.CardOut:
    c = await get(ctx, card_id)
    old, c.video_key = c.video_key, None
    await ctx.media.delete(old)
    return await ctx.views.card(c)


async def voice(ctx: FamilyCtx, card_id: int, audio: UploadFile) -> s.CardOut:
    c = await get(ctx, card_id)
    return await set_voice(ctx, c, await audio.read(ctx.settings.max_upload_bytes + 1))


async def suggest(ctx: FamilyCtx, body: s.SuggestPhraseIn) -> s.PhraseOut:
    phrase = await reminder.suggest_card_phrase(body.name, body.relation, body.about or None, ctx.family.language)
    return s.PhraseOut(phrase=phrase)


async def upload_photo(ctx: FamilyCtx, file: UploadFile) -> s.UrlOut:
    data = await file.read(ctx.settings.max_upload_bytes + 1)
    found = uploads.validate(data, kind=uploads.Kind.image, max_bytes=ctx.settings.max_upload_bytes)
    key = await ctx.media.put(ctx.family.id, "photo", data, found.mime, found.ext)
    url = await ctx.media.url(key)
    if url is None:
        raise ServiceUnavailableError("Хранилище файлов недоступно")
    return s.UrlOut(url=url)
