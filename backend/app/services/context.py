"""Контекст операции: сессия, репозиторий, файлы, сериализация, настройки и «сейчас».

Сервисы получают Ctx вместо request/app — их можно вызывать из API, бота и планировщика
одинаково и тестировать без HTTP.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db import models as m
from app.repositories import Repo
from app.services.media import Media
from app.services.views import Views

Clock = Callable[[], datetime]


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class Ctx:
    session: AsyncSession
    settings: Settings
    media: Media
    now: datetime
    repo: Repo = field(init=False)
    views: Views = field(init=False)

    def __post_init__(self) -> None:
        self.repo = Repo(self.session)
        self.views = Views(self.media)


@dataclass
class FamilyCtx(Ctx):
    """Кабинет родственника или экран пожилого: семья уже найдена и проверена."""

    family: m.Family = field(kw_only=True)
    me: m.Relative | None = field(default=None, kw_only=True)

    @property
    def relative(self) -> m.Relative:
        if self.me is None:
            raise RuntimeError("relative context required")
        return self.me


@dataclass
class ProCtx(Ctx):
    """Сотрудник: админ, поликлиника, врач или волонтёр. Роль и поликлиника проверены по базе."""

    staff: m.Staff = field(kw_only=True)

    @property
    def role(self) -> str:
        return self.staff.role

    @property
    def is_admin(self) -> bool:
        return self.staff.role == "admin"
