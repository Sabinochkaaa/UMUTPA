"""Контекст запроса сотрудника.

RLS выставляется по роли из токена до первого чтения: админ — системный контекст (каждое действие
в аудите), поликлиника и врач — app.clinic_id, волонтёр — app.volunteer_id. Затем строка сотрудника
перечитывается: заблокирован, сменил роль или поликлинику — токен больше не действует.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.api.context import _base
from app.api.deps import SessionDep
from app.api.security import StaffClaimsDep
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.ratelimit import enforce
from app.db.session import scope_clinic, scope_staff, scope_system, scope_volunteer
from app.repositories.care import CareRepo
from app.services.context import ProCtx

CLINIC_ROLES = ("clinic", "doctor")


async def pro_ctx(request: Request, claims: StaffClaimsDep, session: SessionDep) -> ProCtx:
    await scope_staff(session, claims.staff_id)
    if claims.role == "admin":
        await scope_system(session)
    elif claims.role in CLINIC_ROLES:
        if claims.clinic_id is None:
            raise UnauthorizedError()
        await scope_clinic(session, claims.clinic_id)
    elif claims.role == "volunteer":
        await scope_volunteer(session, claims.staff_id)
    else:
        raise UnauthorizedError()
    staff = await CareRepo(session).staff(claims.staff_id)
    if staff is None or staff.status == "blocked" or staff.role != claims.role or (
            claims.role in CLINIC_ROLES and staff.clinic_id != claims.clinic_id):
        raise UnauthorizedError()
    enforce(request, "default", subject=f"s{staff.id}")
    return ProCtx(session=session, staff=staff, **_base(request))  # type: ignore[arg-type]


def _need(*roles: str):  # type: ignore[no-untyped-def]
    async def dep(ctx: Annotated[ProCtx, Depends(pro_ctx)]) -> ProCtx:
        if ctx.staff.role not in roles:
            raise ForbiddenError()
        return ctx

    return dep


StaffCtx = Annotated[ProCtx, Depends(pro_ctx)]
AdminCtx = Annotated[ProCtx, Depends(_need("admin"))]
ManagerCtx = Annotated[ProCtx, Depends(_need("admin", "clinic"))]  # управляет врачами и волонтёрами
MedicCtx = Annotated[ProCtx, Depends(_need("admin", "clinic", "doctor"))]  # работает с пациентами
VolunteerCtx = Annotated[ProCtx, Depends(_need("volunteer"))]
