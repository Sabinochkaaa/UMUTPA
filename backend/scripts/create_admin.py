"""Первый администратор с входом по логину и паролю (сайт /pro/login).

    python -m scripts.create_admin <login> "<Имя>"            # создать; пароль печатается один раз
    python -m scripts.create_admin <login> --reset            # новый пароль существующему сотруднику

Без скрипта: Telegram id из ADMIN_TELEGRAM_IDS входит в /pro из Mini App, аккаунт админа создаётся сам.
"""

from __future__ import annotations

import asyncio
import sys

from app.core.config import get_settings
from app.core.crypto import configure_cipher
from app.core.logging import configure_logging
from app.db import models as m
from app.db.session import Database, scope_system
from app.repositories import Repo
from app.repositories.care import CareRepo
from app.schemas_pro import _login
from app.services.tokens import hash_password, new_password


async def run(login: str, name: str, *, reset: bool) -> str:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.log_json)
    configure_cipher(settings.encryption_keys)
    db = Database(settings)
    password = new_password()
    try:
        async for session in db.session():
            await scope_system(session)
            care = CareRepo(session)
            x = await care.staff_by_login(login)
            if reset:
                if x is None:
                    raise SystemExit(f"Сотрудник {login} не найден")
                x.password_hash = hash_password(password)
                action = "staff.password_reset"
            else:
                if x is not None:
                    raise SystemExit(f"Логин {login} уже занят; для нового пароля добавьте --reset")
                x = m.Staff(role="admin", status="active", name=name, login=login, password_hash=hash_password(password),
                            specialty="", phone="", district="", about="")
                session.add(x)
                await session.flush()
                action = "staff.admin_bootstrap"
            await Repo(session).audit(action=action, actor_type="system", target_type="staff", target_id=x.id)
    finally:
        await db.dispose()
    return password


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    login = _login(args[0]) or ""
    name = args[1] if len(args) > 1 else "Администратор"
    password = asyncio.run(run(login, name, reset="--reset" in sys.argv))
    print(f"Логин: {login}\nПароль: {password}\nСмените пароль после первого входа.")


if __name__ == "__main__":
    main()
