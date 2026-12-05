"""Демо-семья «Сәуле апа» создаётся при старте сервера (DEMO_FAMILY), один раз, и входит по коду 7K2Q9M."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app import demo_data
from app.main import create_app
from scripts.seed_demo import seed
from tests.conftest import make_settings, truncate
from tests.test_core import deployed


async def _start_and_login(db_url: str) -> dict[str, Any]:
    app = create_app(make_settings(database_url=db_url, demo_family=True, jwt_secret="j" * 40,
                                   rate_limit_enabled=False, db_disable_prepared_statements=True))
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.post("/api/auth/code", json={"code": demo_data.FAMILY_CODE})
            assert r.status_code == 200, r.text
            cert = await c.get("/api/certificates/DEMOSABINA")
            assert cert.status_code == 200, cert.text
            return {**r.json(), "cert": cert.json()}


async def test_demo_family_created_once_and_login_works(migrated_db: str) -> None:
    await truncate()
    first = await _start_and_login(migrated_db)
    assert first["elder_name"] == "Сәуле апа"
    assert [x["name"] for x in first["relatives"]] == ["Айгүл", "Ерлан"]
    again = await _start_and_login(migrated_db)  # повторный старт ничего не дублирует
    assert again["relatives"] == first["relatives"]
    # демо-волонтёр с сертификатом за 30 дней, создаётся тоже один раз
    assert first["cert"]["volunteer_name"] == "Идрисова Сабина"
    assert first["cert"]["days"] == 30 and first["cert"]["valid"]
    assert again["cert"] == first["cert"]


async def test_seed_rules_in_production() -> None:
    prod = make_settings(**deployed())
    with pytest.raises(RuntimeError):
        await seed(None, prod)  # type: ignore[arg-type]  # без разрешения — нельзя
    with pytest.raises(RuntimeError):
        await seed(None, prod, reset=True, allow_production=True)  # type: ignore[arg-type]  # сброс — никогда
