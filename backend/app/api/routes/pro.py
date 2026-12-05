"""API сотрудников: администратор, поликлиника, врач, волонтёр (Mini App и сайт, раздел /pro).

Токен сотрудника отдельный от токена родственника (другой audience). Роль и поликлиника
перепроверяются по базе на каждом запросе (app.api.pro_context).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status

from app import schemas_pro as p
from app.api.context import PublicCtx
from app.api.pro_context import AdminCtx, ManagerCtx, MedicCtx, StaffCtx, VolunteerCtx
from app.api.security import get_jwt_service
from app.core.errors import NotFoundError, UnauthorizedError
from app.core.ratelimit import enforce, limit
from app.db import models as m
from app.services import care, staff, volunteers
from app.services.tokens import JwtService

router = APIRouter(prefix="/api/pro", tags=["pro"])
JwtDep = Annotated[JwtService, Depends(get_jwt_service)]
NO_CONTENT = Response(status_code=status.HTTP_204_NO_CONTENT)


async def _auth(ctx: object, jwt: JwtService, x: m.Staff) -> p.StaffAuthOut:
    token, _ = jwt.issue_staff(staff_id=x.id, role=x.role, clinic_id=x.clinic_id)
    return p.StaffAuthOut(token=token, staff=await staff.view_with_clinic(ctx, x))  # type: ignore[arg-type]


# ---------------------------------------------------------------- вход

@router.post("/login", response_model=p.StaffAuthOut, dependencies=[Depends(limit("auth"))])
async def login(body: p.StaffLoginIn, request: Request, ctx: PublicCtx, jwt: JwtDep) -> p.StaffAuthOut:
    try:
        x = await staff.login(ctx, body)
    except UnauthorizedError:
        enforce(request, "auth_code_fail")
        raise
    return await _auth(ctx, jwt, x)


@router.post("/login/telegram", response_model=p.StaffAuthOut | p.Ok, dependencies=[Depends(limit("auth"))])
async def login_telegram(body: p.StaffTelegramIn, ctx: PublicCtx, jwt: JwtDep) -> p.StaffAuthOut | p.Ok:
    """Нет сотрудника с этим Telegram — {ok: false}: показать вход по логину."""
    x = await staff.login_telegram(ctx, body)
    if x is None:
        return p.Ok(ok=False)
    return await _auth(ctx, jwt, x)


@router.get("/clinics/public", response_model=p.PublicClinicOut)
async def public_clinics(ctx: PublicCtx) -> p.PublicClinicOut:
    """Список поликлиник для регистрации волонтёра: название и район."""
    return await staff.public_clinics(ctx)


@router.post("/volunteers/signup", response_model=p.StaffAuthOut, dependencies=[Depends(limit("families"))])
async def volunteer_signup(body: p.VolunteerSignupIn, ctx: PublicCtx, jwt: JwtDep) -> p.StaffAuthOut:
    return await _auth(ctx, jwt, await staff.signup_volunteer(ctx, body))


@router.get("/me", response_model=p.StaffOut)
async def me(ctx: StaffCtx) -> p.StaffOut:
    return await staff.view_with_clinic(ctx, ctx.staff)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(limit("auth"))])
async def change_password(body: p.PasswordChangeIn, ctx: StaffCtx) -> Response:
    await staff.change_password(ctx, body)
    return NO_CONTENT


@router.post("/me/telegram", response_model=p.StaffOut)
async def link_telegram(body: p.StaffTelegramIn, ctx: StaffCtx) -> p.StaffOut:
    return await staff.link_telegram(ctx, body)


# ---------------------------------------------------------------- админ

@router.get("/admin/stats", response_model=p.AdminStatsOut)
async def admin_stats(request: Request, ctx: AdminCtx) -> p.AdminStatsOut:
    return await staff.stats(ctx, rls=request.app.state.db.rls_active)


@router.get("/clinics", response_model=list[p.ClinicOut])
async def list_clinics(ctx: ManagerCtx) -> list[p.ClinicOut]:
    return await staff.list_clinics(ctx)


@router.post("/clinics", response_model=p.NewClinicOut)
async def create_clinic(body: p.ClinicIn, ctx: AdminCtx) -> p.NewClinicOut:
    return await staff.create_clinic(ctx, body)


@router.patch("/clinics/{clinic_id}", response_model=p.ClinicOut)
async def patch_clinic(clinic_id: int, body: p.ClinicPatchIn, ctx: ManagerCtx) -> p.ClinicOut:
    return await staff.patch_clinic(ctx, clinic_id, body)


@router.get("/staff", response_model=list[p.StaffOut])
async def list_staff(ctx: ManagerCtx, role: p.Role | None = None, status_: Annotated[
        p.StaffStatus | None, Query(alias="status")] = None, clinic_id: int | None = None) -> list[p.StaffOut]:
    return await staff.list_staff(ctx, role=role, status=status_, clinic_id=clinic_id)


@router.post("/staff", response_model=p.NewPasswordOut)
async def create_staff(body: p.StaffIn, ctx: ManagerCtx) -> p.NewPasswordOut:
    return await staff.create_staff(ctx, body)


@router.patch("/staff/{staff_id}", response_model=p.StaffOut)
async def patch_staff(staff_id: int, body: p.StaffPatchIn, ctx: ManagerCtx) -> p.StaffOut:
    return await staff.patch_staff(ctx, staff_id, body)


@router.post("/staff/{staff_id}/reset-password", response_model=p.NewPasswordOut)
async def reset_password(staff_id: int, ctx: ManagerCtx) -> p.NewPasswordOut:
    return await staff.reset_password(ctx, staff_id)


@router.post("/staff/{staff_id}/verify", response_model=p.StaffOut)
async def verify_volunteer(staff_id: int, body: p.VolunteerVerifyIn, ctx: ManagerCtx) -> p.StaffOut:
    return await staff.verify_volunteer(ctx, staff_id, body)


@router.post("/certificates/{code}/revoke", response_model=p.CertificateOut)
async def revoke_certificate(code: str, ctx: AdminCtx) -> p.CertificateOut:
    return await volunteers.revoke_certificate(ctx, code)


# ---------------------------------------------------------------- пациенты (врач, поликлиника, админ)

@router.get("/patients", response_model=list[p.PatientBrief])
async def list_patients(ctx: MedicCtx, mine: bool = False, clinic_id: int | None = None) -> list[p.PatientBrief]:
    return await care.list_patients(ctx, mine=mine, clinic_id=clinic_id)


@router.post("/patients", response_model=p.NewPatientOut)
async def create_patient(body: p.NewPatientIn, ctx: MedicCtx) -> p.NewPatientOut:
    return await care.create_patient(ctx, body)


@router.post("/patients/attach", response_model=p.NewPatientOut, dependencies=[Depends(limit("auth"))])
async def attach_patient(body: p.AttachPatientIn, request: Request, ctx: MedicCtx) -> p.NewPatientOut:
    try:
        return await care.attach_patient(ctx, body)
    except NotFoundError:
        enforce(request, "auth_code_fail")
        raise


@router.get("/patients/{family_id}", response_model=p.PatientOut)
async def get_patient(family_id: int, ctx: MedicCtx) -> p.PatientOut:
    return await care.patient(ctx, family_id)


@router.delete("/patients/{family_id}", status_code=status.HTTP_204_NO_CONTENT)
async def detach_patient(family_id: int, ctx: MedicCtx) -> Response:
    """Открепить от поликлиники. Семья и её данные остаются у родных."""
    await care.detach_patient(ctx, family_id)
    return NO_CONTENT


@router.put("/patients/{family_id}/doctor", response_model=p.PatientBrief)
async def set_doctor(family_id: int, ctx: MedicCtx, doctor_id: int | None = None) -> p.PatientBrief:
    return await care.set_doctor(ctx, family_id, doctor_id)


@router.put("/patients/{family_id}/card", response_model=p.CardOut)
async def save_card(family_id: int, body: p.CardIn, ctx: MedicCtx) -> p.CardOut:
    return await care.save_card(ctx, family_id, body)


@router.post("/patients/{family_id}/prescriptions", response_model=p.PrescriptionOut)
async def create_prescription(family_id: int, body: p.PrescriptionIn, ctx: MedicCtx) -> p.PrescriptionOut:
    return await care.create_prescription(ctx, family_id, body)


@router.patch("/prescriptions/{rx_id}", response_model=p.PrescriptionOut)
async def patch_prescription(rx_id: int, body: p.PrescriptionPatchIn, ctx: MedicCtx) -> p.PrescriptionOut:
    return await care.patch_prescription(ctx, rx_id, body)


@router.post("/patients/{family_id}/files", response_model=p.MedFileOut, dependencies=[Depends(limit("uploads"))])
async def upload_file(family_id: int, ctx: MedicCtx, file: Annotated[UploadFile, File()],
                      title: Annotated[str, Form(min_length=1, max_length=120)],
                      kind: Annotated[p.FileKind, Form()] = "analysis") -> p.MedFileOut:
    return await care.upload_file(ctx, family_id, file, kind, title)


@router.delete("/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(file_id: int, ctx: MedicCtx) -> Response:
    await care.delete_file(ctx, file_id)
    return NO_CONTENT


@router.post("/patients/{family_id}/appointments", response_model=p.AppointmentOut)
async def create_appointment(family_id: int, body: p.AppointmentIn, ctx: MedicCtx) -> p.AppointmentOut:
    return await care.create_appointment(ctx, family_id, body)


@router.patch("/appointments/{appt_id}", response_model=p.AppointmentOut)
async def patch_appointment(appt_id: int, body: p.AppointmentPatchIn, ctx: MedicCtx) -> p.AppointmentOut:
    return await care.patch_appointment(ctx, appt_id, body)


@router.get("/agenda", response_model=list[p.AppointmentOut])
async def agenda(ctx: MedicCtx, days: Annotated[int, Query(ge=1, le=31)] = 7,
                 clinic_id: int | None = None) -> list[p.AppointmentOut]:
    return await care.clinic_agenda(ctx, days, clinic_id)


# ---------------------------------------------------------------- волонтёр

@router.get("/volunteer/requests", response_model=list[p.HelpRequestOut])
async def help_requests(ctx: VolunteerCtx) -> list[p.HelpRequestOut]:
    return await volunteers.open_requests(ctx)


@router.post("/volunteer/requests/{req_id}/offer", response_model=p.VolunteerLinkOut)
async def offer(req_id: int, body: p.OfferIn, ctx: VolunteerCtx) -> p.VolunteerLinkOut:
    return await volunteers.offer(ctx, req_id, body)


@router.get("/volunteer/links", response_model=list[p.VolunteerLinkOut])
async def my_links(ctx: VolunteerCtx) -> list[p.VolunteerLinkOut]:
    return await volunteers.my_links(ctx)


@router.post("/volunteer/links/{link_id}/visits", response_model=p.VisitOut)
async def add_visit(link_id: int, body: p.VisitIn, ctx: VolunteerCtx) -> p.VisitOut:
    return await volunteers.add_visit(ctx, link_id, body)


@router.get("/volunteer/progress", response_model=p.ProgressOut)
async def progress(ctx: VolunteerCtx) -> p.ProgressOut:
    return await volunteers.progress(ctx)


@router.post("/volunteer/certificates", response_model=p.CertificateOut)
async def issue_certificate(ctx: VolunteerCtx) -> p.CertificateOut:
    return await volunteers.issue_certificate(ctx)



