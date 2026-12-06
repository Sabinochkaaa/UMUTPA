"""Кабинет родственника (Mini App и сайт). Все данные — только семьи из JWT."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status

from app import schemas as s
from app.api.context import CabinetCtx
from app.core.errors import ServiceUnavailableError
from app.core.ratelimit import limit
from app.services import cards, companion, drafts, events, geo, insights, memories, schedule, tasks
from app.services import family as family_service
from app.services import reports as report_service
from app.services.media import media_family_id
from app.services.tts import VOICES, synthesize_to_media

router = APIRouter(prefix="/api", tags=["cabinet"])
NO_CONTENT = Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- семья

@router.get("/family", response_model=s.FamilyOut)
async def get_family(ctx: CabinetCtx) -> s.FamilyOut:
    return await family_service.view(ctx)


@router.patch("/family", response_model=s.FamilyOut)
async def patch_family(body: s.FamilyPatchIn, ctx: CabinetCtx) -> s.FamilyOut:
    return await family_service.patch(ctx, body)


@router.post("/family/elder-link/rotate", response_model=s.FamilyOut)
async def rotate_elder_link(ctx: CabinetCtx) -> s.FamilyOut:
    return await family_service.rotate_elder_link(ctx)


@router.get("/family/export")
async def export_family(ctx: CabinetCtx) -> dict[str, Any]:
    return await family_service.export(ctx)


@router.delete("/family", status_code=status.HTTP_204_NO_CONTENT)
async def delete_family(ctx: CabinetCtx) -> Response:
    await family_service.delete(ctx)
    return NO_CONTENT


@router.delete("/family/me/telegram", status_code=status.HTTP_204_NO_CONTENT)
async def logout_telegram(request: Request, ctx: CabinetCtx) -> Response:
    """Выйти из аккаунта в Telegram (Mini App): Telegram отвязывается, участник остаётся в семье."""
    tg_id = await family_service.logout_telegram(ctx.repo, ctx.relative)
    bot = getattr(request.app.state, "bot", None)
    if tg_id is not None and bot is not None:
        await bot.farewell(tg_id, ctx.relative.language)
    return NO_CONTENT


@router.delete("/family/me", status_code=status.HTTP_204_NO_CONTENT)
async def leave_family(ctx: CabinetCtx) -> Response:
    await family_service.leave(ctx)
    return NO_CONTENT


# ---------------------------------------------------------------- задачи

@router.get("/tasks", response_model=list[s.TaskOut])
async def list_tasks(ctx: CabinetCtx) -> list[s.TaskOut]:
    return await tasks.list_(ctx)


@router.get("/tasks/{task_id}", response_model=s.TaskDetailOut)
async def get_task(task_id: int, ctx: CabinetCtx) -> s.TaskDetailOut:
    return await tasks.detail(ctx, task_id)


@router.post("/tasks", response_model=s.TaskOut)
async def create_task(body: s.TaskIn, ctx: CabinetCtx) -> s.TaskOut:
    return await tasks.create(ctx, body)


@router.patch("/tasks/{task_id}", response_model=s.TaskOut)
async def patch_task(task_id: int, body: s.TaskPatchIn, ctx: CabinetCtx) -> s.TaskOut:
    return await tasks.patch(ctx, task_id, body)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: int, ctx: CabinetCtx) -> Response:
    await tasks.deactivate(ctx, task_id)
    return NO_CONTENT


@router.post("/tasks/{task_id}/remind-now", response_model=s.EventOut)
async def remind_now(task_id: int, ctx: CabinetCtx) -> s.EventOut:
    return await tasks.remind_now(ctx, task_id)


# ---------------------------------------------------------------- черновики

@router.post("/drafts", response_model=s.DraftOut, dependencies=[Depends(limit("drafts"))])
async def create_draft(body: s.DraftCreateIn, ctx: CabinetCtx) -> s.DraftOut:
    image = drafts.image_data_url(body.image_data_url, ctx.settings.max_upload_bytes) if body.image_data_url else None
    d = await drafts.create(ctx, text=body.text or "", image_url=image,
                            source=body.text or "[фото]")
    return drafts.out(d)


@router.get("/drafts/{draft_id}", response_model=s.DraftOut)
async def get_draft(draft_id: int, ctx: CabinetCtx) -> s.DraftOut:
    return drafts.out(await drafts.get(ctx, draft_id))


@router.patch("/drafts/{draft_id}", response_model=s.DraftOut, dependencies=[Depends(limit("drafts"))])
async def patch_draft(draft_id: int, body: s.DraftPatchIn, ctx: CabinetCtx) -> s.DraftOut:
    return drafts.out(await drafts.patch(ctx, draft_id, body))


@router.post("/drafts/{draft_id}/confirm", response_model=s.DraftOut)
async def confirm_draft(draft_id: int, ctx: CabinetCtx) -> s.DraftOut:
    return drafts.out(await drafts.confirm(ctx, draft_id))


@router.post("/drafts/{draft_id}/reject", response_model=s.DraftOut)
async def reject_draft(draft_id: int, ctx: CabinetCtx) -> s.DraftOut:
    return drafts.out(await drafts.reject(ctx, draft_id))


@router.get("/voices", response_model=list[s.VoiceOut])
async def voices(ctx: CabinetCtx) -> list[s.VoiceOut]:
    """Четыре голоса озвучки на выбор семьи: PATCH /api/family {voice}."""
    return [s.VoiceOut(id=k, name=v["name"], gender=v["gender"]) for k, v in VOICES.items()]  # type: ignore[arg-type]


@router.get("/diag/media", include_in_schema=False, dependencies=[Depends(limit("voice"))])
async def diag_media(ctx: CabinetCtx, request: Request) -> dict[str, object]:
    """Почему нет озвучки: настроен ли ElevenLabs/OpenAI и принимает ли файлы Storage. Без секретов."""
    from app.services import tts
    from app.services.openai_client import ai_enabled

    return {"elevenlabs": tts.elevenlabs_enabled(), "openai": ai_enabled(),
            "storage": await request.app.state.storage.probe()}


@router.post("/tts/preview", response_model=s.AudioUrlOut, dependencies=[Depends(limit("voice"))])
async def preview_phrase(body: s.PreviewIn, ctx: CabinetCtx) -> s.AudioUrlOut:
    token = media_family_id.set(ctx.family.id)
    try:
        key = await synthesize_to_media(body.text, ctx.family.language, timeout=15,
                                        voice=body.voice or ctx.family.voice)
    finally:
        media_family_id.reset(token)
    return s.AudioUrlOut(audio_url=await ctx.media.url(key))


# ---------------------------------------------------------------- сегодня, расписание, события

@router.get("/today", response_model=s.TodayOut)
async def today(ctx: CabinetCtx) -> s.TodayOut:
    return await schedule.today(ctx)


@router.get("/schedule", response_model=list[s.ScheduleItemOut])
async def get_schedule(ctx: CabinetCtx, start: Annotated[datetime, Query(alias="from")],
                       end: Annotated[datetime, Query(alias="to")]) -> list[s.ScheduleItemOut]:
    return await schedule.schedule(ctx, start, end)


@router.patch("/events/{event_id}", response_model=s.EventOut)
async def patch_event(event_id: int, body: s.EventPatchIn, ctx: CabinetCtx) -> s.EventOut:
    e = await events.relative_action(ctx.repo, ctx.family, ctx.relative, event_id, body.action, ctx.now)
    return await ctx.views.event(e, ctx.family.relatives)


# ---------------------------------------------------------------- отчёт

@router.get("/report", response_model=s.ReportOut)
async def get_report(ctx: CabinetCtx, period: Literal["day", "week"] = "day",
                     lang: Literal["kk", "ru"] = "ru") -> s.ReportOut:
    report = await report_service.build(ctx.repo, ctx.family, period, lang, ctx.now)
    return s.ReportOut.model_validate(report.to_json())


@router.post("/report/send", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(limit("drafts"))])
async def send_report(ctx: CabinetCtx, period: Literal["day", "week"] = "day") -> Response:
    sent = await report_service.enqueue(ctx.repo, ctx.family, period, ctx.now, ctx.settings,
                                        key_suffix=f"manual:{int(ctx.now.timestamp())}")
    if not sent:
        raise ServiceUnavailableError("В семье нет никого с Telegram", code="no_recipients")
    return NO_CONTENT


# ---------------------------------------------------------------- карточки и файлы

@router.get("/cards", response_model=list[s.CardOut])
async def list_cards(ctx: CabinetCtx) -> list[s.CardOut]:
    return await cards.list_(ctx)


@router.post("/cards/suggest-phrase", response_model=s.PhraseOut, dependencies=[Depends(limit("drafts"))])
async def suggest_phrase(body: s.SuggestPhraseIn, ctx: CabinetCtx) -> s.PhraseOut:
    return await cards.suggest(ctx, body)


@router.post("/cards", response_model=s.CardOut)
async def create_card(body: s.CardIn, ctx: CabinetCtx) -> s.CardOut:
    return await cards.create(ctx, body)


@router.get("/insights", response_model=s.InsightsOut, dependencies=[Depends(limit("drafts"))])
async def get_insights(ctx: CabinetCtx, lang: Literal["kk", "ru"] | None = None) -> s.InsightsOut:
    """Сводка для врача за 30 дней и «Ранние признаки»."""
    return await insights.build(ctx, lang or ctx.relative.language)


@router.get("/talks", response_model=list[s.TalkOut])
async def get_talks(ctx: CabinetCtx, days: Annotated[int, Query(ge=1, le=31)] = 7) -> list[s.TalkOut]:
    """О чём спрашивал близкий у агента-собеседника и что тот ответил."""
    return await companion.recent(ctx, days)


@router.get("/geo", response_model=s.GeoOut)
async def get_geo(ctx: CabinetCtx) -> s.GeoOut:
    """Карта: последняя точка, путь за 12 часов, домашняя зона."""
    return await geo.view(ctx)


@router.patch("/geo", response_model=s.GeoOut)
async def patch_geo(body: s.GeoPatchIn, ctx: CabinetCtx) -> s.GeoOut:
    return await geo.patch(ctx, body)


@router.get("/memories", response_model=list[s.MemoryOut])
async def list_memories(ctx: CabinetCtx) -> list[s.MemoryOut]:
    """«О себе»: альбомы и заметки о жизни близкого."""
    return await memories.list_(ctx)


@router.post("/memories", response_model=s.MemoryOut, dependencies=[Depends(limit("uploads"))])
async def create_memory(body: s.MemoryIn, ctx: CabinetCtx) -> s.MemoryOut:
    return await memories.create(ctx, body)


@router.patch("/memories/{memory_id}", response_model=s.MemoryOut)
async def patch_memory(memory_id: int, body: s.MemoryPatchIn, ctx: CabinetCtx) -> s.MemoryOut:
    return await memories.patch(ctx, memory_id, body)


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(memory_id: int, ctx: CabinetCtx) -> Response:
    await memories.delete(ctx, memory_id)
    return NO_CONTENT


@router.post("/cards/me", response_model=s.CardOut)
async def my_card(ctx: CabinetCtx) -> s.CardOut:
    """Своя карточка: открыть или создать, чтобы записать кружок для «Кто это?»."""
    return await cards.my_card(ctx)


@router.patch("/cards/{card_id}", response_model=s.CardOut)
async def patch_card(card_id: int, body: s.CardPatchIn, ctx: CabinetCtx) -> s.CardOut:
    return await cards.patch(ctx, card_id, body)


@router.delete("/cards/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_card(card_id: int, ctx: CabinetCtx) -> Response:
    await cards.delete(ctx, card_id)
    return NO_CONTENT


@router.post("/cards/{card_id}/voice", response_model=s.CardOut, dependencies=[Depends(limit("uploads"))])
async def card_voice(card_id: int, ctx: CabinetCtx, audio: Annotated[UploadFile, File()]) -> s.CardOut:
    return await cards.voice(ctx, card_id, audio)


@router.post("/cards/{card_id}/video", response_model=s.CardOut, dependencies=[Depends(limit("uploads"))])
async def card_video(card_id: int, ctx: CabinetCtx, video: Annotated[UploadFile, File()]) -> s.CardOut:
    """Видео-кружок (до ~15 с, MP4 или WebM): пожилой увидит его в «Кто это?»."""
    return await cards.video(ctx, card_id, video)


@router.delete("/cards/{card_id}/video", response_model=s.CardOut)
async def card_video_delete(card_id: int, ctx: CabinetCtx) -> s.CardOut:
    return await cards.drop_video(ctx, card_id)


@router.post("/uploads/photo", response_model=s.UrlOut, dependencies=[Depends(limit("uploads"))])
async def upload_photo(ctx: CabinetCtx, file: Annotated[UploadFile, File()]) -> s.UrlOut:
    return await cards.upload_photo(ctx, file)
