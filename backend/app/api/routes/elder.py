"""Экран пожилого: /api/elder/{token}/... Токен в пути маскируется в логах."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app import schemas as s
from app.api.context import ElderCtx
from app.core.ratelimit import limit
from app.services import companion, elder, geo

router = APIRouter(prefix="/api/elder/{token}", tags=["elder"])


@router.get("/poll", response_model=s.ElderPollOut, dependencies=[Depends(limit("poll"))])
async def poll(ctx: ElderCtx) -> s.ElderPollOut:
    return await elder.poll(ctx)


@router.get("/schedule", response_model=s.ElderScheduleOut, dependencies=[Depends(limit("elder"))])
async def schedule(ctx: ElderCtx) -> s.ElderScheduleOut:
    """Дела на 4 дня вперёд: приложение на телефоне ставит по ним уведомления за 10, 5 минут и в срок."""
    return await elder.schedule(ctx)


@router.post("/events/{event_id}/ack", response_model=s.ElderAckOut, dependencies=[Depends(limit("elder"))])
async def ack(event_id: int, ctx: ElderCtx) -> s.ElderAckOut:
    return await elder.ack(ctx, event_id)


@router.post("/events/{event_id}/snooze", response_model=s.ElderSnoozeOut, dependencies=[Depends(limit("elder"))])
async def snooze(event_id: int, ctx: ElderCtx) -> s.ElderSnoozeOut:
    return await elder.snooze(ctx, event_id)


@router.post("/voice", response_model=s.ElderVoiceOut, dependencies=[Depends(limit("voice"))])
async def voice(ctx: ElderCtx, audio: Annotated[UploadFile, File()],
                event_id: Annotated[int | None, Form()] = None) -> s.ElderVoiceOut:
    return await elder.voice(ctx, event_id, audio)


@router.post("/companion", response_model=s.CompanionOut, dependencies=[Depends(limit("voice"))])
async def companion_reply(ctx: ElderCtx, mode: Annotated[Literal["ask", "talk"], Form()],
                          audio: Annotated[UploadFile | None, File()] = None,
                          text: Annotated[str | None, Form(max_length=400)] = None,
                          history: Annotated[str | None, Form(max_length=4000)] = None,
                          memory_id: Annotated[int | None, Form()] = None) -> s.CompanionOut:
    """Агент-собеседник: вопрос близкого («какой сегодня день?») или разговор по воспоминаниям."""
    return await companion.respond(ctx, mode=mode, audio=audio, text=text, history=history, memory_id=memory_id)


@router.get("/check", response_model=s.ElderCheckOut, dependencies=[Depends(limit("elder"))])
async def check(ctx: ElderCtx, type: Annotated[str, Query(max_length=10)] = "med") -> s.ElderCheckOut:
    return await elder.check(ctx)


@router.get("/cards", response_model=list[s.CardOut], dependencies=[Depends(limit("elder"))])
async def cards(ctx: ElderCtx) -> list[s.CardOut]:
    return await elder.cards(ctx)


@router.get("/memories", response_model=list[s.MemoryOut], dependencies=[Depends(limit("elder"))])
async def memories(ctx: ElderCtx) -> list[s.MemoryOut]:
    """«Мен туралы / О себе»: альбомы и заметки, которые добавили родные."""
    return await elder.memories(ctx)


@router.post("/location", response_model=s.LocationAckOut, dependencies=[Depends(limit("poll"))])
async def location(ctx: ElderCtx, body: s.LocationIn) -> s.LocationAckOut:
    """Точка с телефона близкого (если семья включила карту)."""
    return await geo.record(ctx, body)


@router.post("/lost", response_model=s.LostOut, dependencies=[Depends(limit("elder"))])
async def lost(ctx: ElderCtx, body: s.LostIn) -> s.LostOut:
    return await geo.lost(ctx, body)


@router.post("/sos", response_model=s.SosOut, dependencies=[Depends(limit("elder"))])
async def sos(ctx: ElderCtx) -> s.SosOut:
    return await elder.sos(ctx)
