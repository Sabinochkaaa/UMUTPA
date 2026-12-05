from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.core.config import Environment, normalize_db_url
from app.core.logging import configure_logging, mask_path, scrub_text
from app.main import create_app

from .conftest import make_settings

SECRET = "x" * 40


def deployed(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "env": Environment.production,
        "public_base_url": "https://umutpa.example",
        "openai_api_key": "sk-test",
        "telegram_bot_token": "123:abc",
        "telegram_webhook_secret": SECRET,
        "jwt_secret": SECRET,
        "supabase_url": "https://ref.supabase.co",
        "supabase_service_key": "service",
        "direct_database_url": "postgresql+asyncpg://u:p@pooler:5432/postgres",
        "bot_username": "umutpa_bot",
        "field_encryption_keys": "ZGV2LW9ubHkta2V5LWRvLW5vdC11c2UtaW4tcHJvZCE=",
        "telegram_setup_on_start": False,
    }
    values.update(overrides)
    return values


class TestSettings:
    def test_production_with_full_env_is_valid(self) -> None:
        s = make_settings(**deployed())
        assert s.is_production
        assert s.docs_enabled is False
        assert s.ssl_required is True

    @pytest.mark.parametrize("missing", ["openai_api_key", "telegram_bot_token", "jwt_secret", "supabase_service_key"])
    def test_production_refuses_missing_secret(self, missing: str) -> None:
        with pytest.raises(ValidationError, match="Небезопасное окружение"):
            make_settings(**deployed(**{missing: None}))

    def test_webhook_secret_derived_from_jwt_secret(self) -> None:
        a = make_settings(**deployed(telegram_webhook_secret=None))
        b = make_settings(**deployed(telegram_webhook_secret=None))
        assert a.telegram_webhook_secret is not None and b.telegram_webhook_secret is not None
        value = a.telegram_webhook_secret.get_secret_value()
        assert value == b.telegram_webhook_secret.get_secret_value()
        assert re.fullmatch(r"[A-Za-z0-9_-]{43}", value)
        assert value not in repr(a)

    def test_plain_postgres_urls_use_asyncpg(self) -> None:
        s = make_settings(
            **deployed(
                database_url="postgresql://u:p@db.example:5432/postgres",
                direct_database_url="postgres://o:p@db.example:5432/postgres",
            )
        )
        assert str(s.database_url).startswith("postgresql+asyncpg://u:p@db.example")
        assert s.migrations_database_url.startswith("postgresql+asyncpg://o:p@db.example")

    @pytest.mark.parametrize(
        "raw",
        [
            "postgresql://postgres:pa@ss#w/rd@db.example:5432/postgres",
            "postgresql://postgres+asyncpg:pa@ss#w/rd@db.example:5432/postgres?",
            "postgresql+asyncpg://postgres+asyncpg:[pa@ss#w/rd]@db.example:5432/postgres",
            ' "postgres://postgres:pa%40ss%23w%2Frd@db.example:5432/postgres" ',
            "DIRECT_DATABASE_URL=postgresql://postgres:pa@ss#w/rd@db.example:5432/postgres",
        ],
    )
    def test_messy_supabase_urls_normalized(self, raw: str) -> None:
        from sqlalchemy.engine import make_url

        url = make_url(normalize_db_url(raw) or "")
        assert url.drivername == "postgresql+asyncpg"
        assert url.username == "postgres"
        assert url.password == "pa@ss#w/rd"
        assert url.host == "db.example" and url.port == 5432 and url.database == "postgres"

    def test_production_requires_https(self) -> None:
        with pytest.raises(ValidationError, match="https"):
            make_settings(**deployed(public_base_url="http://umutpa.example"))

    def test_short_jwt_secret_rejected(self) -> None:
        with pytest.raises(ValidationError, match="JWT_SECRET короче"):
            make_settings(**deployed(jwt_secret="short"))

    def test_seed_demo_forbidden_in_production(self) -> None:
        with pytest.raises(ValidationError, match="SEED_DEMO"):
            make_settings(**deployed(seed_demo=True))

    def test_cors_wildcard_rejected(self) -> None:
        with pytest.raises(ValidationError, match="CORS"):
            make_settings(cors_origins="*")

    def test_cors_csv_parsed(self) -> None:
        assert make_settings(cors_origins="https://a.kz, https://b.kz").cors_origins == ["https://a.kz", "https://b.kz"]

    def test_secrets_hidden_in_repr(self) -> None:
        assert SECRET not in repr(make_settings(**deployed()))

    def test_development_needs_no_secrets(self) -> None:
        s = make_settings(env=Environment.development)
        assert s.docs_enabled and not s.ssl_required


class TestRedaction:
    def test_elder_token_masked(self) -> None:
        assert mask_path("/api/elder/abcDEF123_-/poll") == "/api/elder/***/poll"
        assert mask_path("/e/abcDEF123") == "/e/***"

    def test_known_secret_formats_scrubbed(self) -> None:
        text = "bot 1234567890:AAH" + "a" * 33 + " key sk-proj-" + "b" * 20
        out = scrub_text(text)
        assert "AAH" not in out and "sk-proj" not in out

    def test_sensitive_keys_redacted_in_json_logs(self, capsys: pytest.CaptureFixture[str]) -> None:
        configure_logging("INFO", json=True)
        logging.getLogger("t").info("x")  # stdlib идёт через тот же рендерер
        from app.core.logging import get_logger

        get_logger("t").info("evt", authorization="Bearer abc", phone="+77001234567", path="/e/tok123")
        line = capsys.readouterr().out.strip().splitlines()[-1]
        data = json.loads(line)
        assert data["authorization"] == "[redacted]"
        assert data["phone"] == "[redacted]"
        assert data["path"] == "/e/***"


class TestHttp:
    async def test_live(self, client: AsyncClient) -> None:
        r = await client.get("/health/live")
        assert r.status_code == 200 and r.json() == {"status": "ok"}

    async def test_ready_with_database(self, client: AsyncClient) -> None:
        r = await client.get("/health/ready")
        assert r.status_code == 200
        assert r.json()["checks"]["database"] == "ok"

    async def test_ready_fails_without_database(self) -> None:
        app = create_app(make_settings(database_url="postgresql+asyncpg://app:app@127.0.0.1:1/none"))
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
                r = await c.get("/health/ready")
        assert r.status_code == 503
        assert r.json()["checks"]["database"] == "fail"

    async def test_request_id_header(self, client: AsyncClient) -> None:
        r = await client.get("/health/live", headers={"X-Correlation-Id": "abcdef1234"})
        assert len(r.headers["x-request-id"]) == 32
        assert r.headers["x-correlation-id"] == "abcdef1234"

    async def test_unsafe_correlation_id_replaced(self, client: AsyncClient) -> None:
        r = await client.get("/health/live", headers={"X-Correlation-Id": "bad\nvalue injected"})
        assert r.headers["x-correlation-id"] == r.headers["x-request-id"]

    async def test_unified_404(self, client: AsyncClient) -> None:
        r = await client.get("/api/nope")
        body = r.json()
        assert r.status_code == 404
        assert body["error"]["code"] == "not_found"
        assert body["detail"] == body["error"]["message"]
        assert body["error"]["request_id"] == r.headers["x-request-id"]

    async def test_unhandled_error_hides_internals(self, settings: object) -> None:
        app = create_app(make_settings())

        @app.get("/boom")
        async def boom() -> None:
            raise RuntimeError("secret internal detail")

        async with app.router.lifespan_context(app):
            transport = ASGITransport(app=app, raise_app_exceptions=False)
            async with AsyncClient(transport=transport, base_url="http://t") as c:
                r = await c.get("/boom")
        assert r.status_code == 500
        assert "secret internal detail" not in r.text
        assert r.json()["error"]["code"] == "internal_error"

    async def test_docs_disabled_in_production(self) -> None:
        app = create_app(make_settings(**deployed(), database_url="postgresql+asyncpg://a:b@localhost/x"))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://t") as c:
            assert (await c.get("/docs")).status_code == 404
            assert (await c.get("/openapi.json")).status_code == 404


class TestFrontend:
    async def test_spa_fallback_and_api_404(self, tmp_path: Path) -> None:
        (tmp_path / "index.html").write_text("<html>spa</html>")
        (tmp_path / "assets").mkdir()
        (tmp_path / "assets" / "a.js").write_text("console.log(1)")
        (tmp_path / "manifest.webmanifest").write_text("{}")
        app = create_app(make_settings(frontend_dist_dir=str(tmp_path)))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            assert "spa" in (await c.get("/e/sometoken")).text
            assert "spa" in (await c.get("/app/drafts/1")).text
            assert (await c.get("/assets/a.js")).status_code == 200
            assert (await c.get("/manifest.webmanifest")).text == "{}"
            r = await c.get("/api/unknown")
            assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
            assert "spa" in (await c.get("/../../etc/passwd")).text
