"""Кабинет родственника: раздел «Врач» (назначения, записи, анализы) и «Волонтёры».
И публичная проверка сертификата волонтёра по QR."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, Response, UploadFile, status

from app import schemas_pro as p
from app.api.context import CabinetCtx, PublicCtx
from app.core.ratelimit import limit
from app.services import care, volunteers

router = APIRouter(prefix="/api", tags=["care"])
NO_CONTENT = Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/care", response_model=p.CareOut)
async def get_care(ctx: CabinetCtx) -> p.CareOut:
    return await care.family_view(ctx)


@router.post("/care/prescriptions/{rx_id}/bought", response_model=p.PrescriptionOut)
async def bought(rx_id: int, ctx: CabinetCtx) -> p.PrescriptionOut:
    return await care.mark_bought(ctx, rx_id)


@router.post("/care/files", response_model=p.MedFileOut, dependencies=[Depends(limit("uploads"))])
async def upload(ctx: CabinetCtx, file: Annotated[UploadFile, File()],
                 title: Annotated[str, Form(min_length=1, max_length=120)],
                 kind: Annotated[p.FileKind, Form()] = "analysis") -> p.MedFileOut:
    return await care.family_upload(ctx, file, kind, title)


@router.delete("/care/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(file_id: int, ctx: CabinetCtx) -> Response:
    await care.family_delete_file(ctx, file_id)
    return NO_CONTENT


@router.get("/volunteers", response_model=p.FamilyVolunteersOut)
async def family_volunteers(ctx: CabinetCtx) -> p.FamilyVolunteersOut:
    return await volunteers.family_view(ctx)


@router.post("/volunteers/requests", response_model=p.HelpRequestOut)
async def create_request(body: p.HelpRequestIn, ctx: CabinetCtx) -> p.HelpRequestOut:
    return await volunteers.create_request(ctx, body)


@router.patch("/volunteers/requests/{req_id}", response_model=p.HelpRequestOut)
async def patch_request(req_id: int, body: p.HelpRequestPatchIn, ctx: CabinetCtx) -> p.HelpRequestOut:
    return await volunteers.patch_request(ctx, req_id, body)


@router.post("/volunteers/links/{link_id}", response_model=p.FamilyVolunteersOut)
async def link_action(link_id: int, body: p.LinkActionIn, ctx: CabinetCtx) -> p.FamilyVolunteersOut:
    return await volunteers.link_action(ctx, link_id, body)


@router.post("/volunteers/visits/{visit_id}", response_model=p.VisitOut)
async def review_visit(visit_id: int, body: p.ReviewIn, ctx: CabinetCtx) -> p.VisitOut:
    return await volunteers.review_visit(ctx, visit_id, body)


@router.get("/volunteers/rating", response_model=p.RatingOut, dependencies=[Depends(limit("default"))])
async def volunteer_rating(ctx: PublicCtx) -> p.RatingOut:
    """Публичный рейтинг волонтёров: имя, район, поликлиника, дни помощи. Данных семей нет."""
    return await volunteers.rating(ctx)


@router.get("/certificates/{code}", response_model=p.CertificateOut, dependencies=[Depends(limit("auth"))])
async def certificate(code: Annotated[str, Path(min_length=6, max_length=16, pattern=r"^[A-Za-z0-9]+$")],
                      ctx: PublicCtx) -> p.CertificateOut:
    return await volunteers.verify_certificate(ctx, code)
