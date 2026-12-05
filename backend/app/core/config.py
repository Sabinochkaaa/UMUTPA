"""Настройки приложения из переменных окружения.

Приложение не стартует с неполным или небезопасным окружением: в staging и
production все секреты обязательны, `PUBLIC_BASE_URL` только https, демо-сид
запрещён. Значения секретов хранятся как `SecretStr` и не попадают в repr/логи.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
from enum import StrEnum
from functools import lru_cache
from typing import Annotated, Self
from urllib.parse import quote, unquote

from pydantic import AliasChoices, AnyHttpUrl, Field, PostgresDsn, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DB_SCHEME = re.compile(r"^postgres(?:ql)?(?:\+\w+)?://", re.IGNORECASE)


def normalize_db_url(raw: str) -> str | None:
    """Приводит строку подключения из панели Supabase к виду postgresql+asyncpg://.

    Терпит типичные ошибки при вставке: кавычки и `KEY=` вокруг значения,
    `[пароль]` в квадратных скобках из шаблона, хвостовой `?`, лишний `+asyncpg`
    в имени пользователя и не экранированные спецсимволы в пароле.
    Значение нигде не логируется.
    """
    v = raw.strip().strip("\"'").strip()
    if "=" in v.split("://", 1)[0]:
        v = v.split("=", 1)[1].strip().strip("\"'")
    if not v:
        return None
    m = _DB_SCHEME.match(v)
    if not m:
        return v
    rest = v[m.end() :].rstrip("?")
    if "@" in rest:
        userinfo, _, hostpart = rest.rpartition("@")
        user, sep, password = userinfo.partition(":")
        user = unquote(user)
        user = re.sub(r"\+\w+$", "", user)
        if password.startswith("[") and password.endswith("]"):
            password = password[1:-1]
        password = quote(unquote(password), safe="")
        rest = quote(user, safe=".") + (sep + password if sep else "") + "@" + hostpart
    return "postgresql+asyncpg://" + rest


class Environment(StrEnum):
    development = "development"
    test = "test"
    staging = "staging"
    production = "production"


MIN_SECRET_LEN = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    # --- окружение
    env: Environment = Environment.development
    log_level: str = "INFO"
    log_json: bool = True
    app_version: str = Field(default="dev", validation_alias="RAILWAY_GIT_COMMIT_SHA")

    # --- HTTP
    public_base_url: AnyHttpUrl = AnyHttpUrl("http://localhost:8000")
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    max_body_bytes: int = 1_000_000  # JSON и формы без файлов
    max_upload_bytes: int = 10_000_000  # фото и аудио
    request_timeout_seconds: float = 60.0
    enable_docs: bool | None = None  # None → включено везде, кроме production
    frontend_dist_dir: str = "../frontend/dist"  # собранный Vue; в Docker — /app/static

    # --- база
    database_url: PostgresDsn = PostgresDsn("postgresql+asyncpg://app:app@localhost:5432/app")
    # Прямое подключение или session pooler Supabase: миграции и advisory lock планировщика.
    direct_database_url: PostgresDsn | None = None
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_pool_timeout_seconds: float = 10.0
    db_statement_timeout_ms: int = 15_000
    # Supavisor в transaction mode не поддерживает prepared statements.
    db_disable_prepared_statements: bool = True
    # Роль с RLS: если сервер подключён владельцем базы, каждая транзакция идёт через SET LOCAL ROLE.
    # Пусто — не переключаться. Сервер проверяет это на старте и сообщает в /health/ready.
    db_set_role: Annotated[str, Field(pattern=r"^[a-z_][a-z0-9_]{0,62}$")] | None = "app_backend"
    # Администраторы: Telegram id через запятую. Команда /admin в боте показывает сводку без личных данных.
    admin_telegram_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    db_ssl_required: bool | None = None  # None → требовать TLS в staging и production
    # CA Supabase (prod-ca-2021.crt) для verify-full; без него — sslmode=require.
    db_ssl_root_cert: str | None = None

    # --- секреты и внешние сервисы
    openai_api_key: SecretStr | None = None
    openai_text_model: str = "gpt-6.1-terra"
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_tts_voice: str = "marin"
    openai_stt_model: str = "gpt-transcribe"
    ai_disabled: bool = False

    telegram_bot_token: SecretStr | None = None
    telegram_webhook_secret: SecretStr | None = None
    bot_username: str = ""
    miniapp_short_name: str = ""

    jwt_ttl_seconds: int = Field(default=24 * 3600, ge=300, le=7 * 24 * 3600)
    # ТЗ допускает 24 ч; держим 1 ч: initData нужна только для обмена на JWT при открытии Mini App.
    initdata_max_age_seconds: int = Field(default=3600, ge=60, le=24 * 3600)
    jwt_secret: SecretStr | None = None
    # Предыдущий ключ: токены, подписанные им, принимаются до истечения — ротация без разлогина.
    jwt_secret_previous: SecretStr | None = None

    # Ключи Fernet через запятую, первый — текущий. Сгенерировать: python -m app.core.crypto
    field_encryption_keys: Annotated[list[SecretStr], NoDecode] = Field(default_factory=list)

    supabase_url: AnyHttpUrl | None = None
    # SUPABASE_SECRET_KEY — имя нового секретного ключа Supabase (sb_secret_...); оба имени равноправны.
    supabase_service_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("SUPABASE_SERVICE_KEY", "SUPABASE_SECRET_KEY")
    )
    supabase_storage_bucket: str = "media"

    resend_api_key: SecretStr | None = Field(  # письма: код входа и оповещения без Telegram
        default=None, validation_alias=AliasChoices("RESEND_API_KEY", "RESEND_EMAIL", "RESEND_KEY")
    )
    email_from: str = "Umutpa <onboarding@resend.dev>"

    sentry_dsn: SecretStr | None = None
    sentry_traces_sample_rate: float = 0.0

    # --- продукт
    demo_miss_seconds: int = 20
    seed_demo: bool = False
    # Демо-семья «Сәуле апа» (код 7K2Q9M) для показа на живом сайте: создаётся один раз, если её нет.
    # Данные выдуманные и изолированы RLS, как у любой семьи; поэтому разрешено и в production.
    demo_family: bool = True
    scheduler_enabled: bool = True
    scheduler_interval_seconds: int = Field(default=15, ge=5, le=60)
    # Регистрировать webhook, команды и кнопку меню Mini App при старте (идемпотентно).
    telegram_setup_on_start: bool | None = None  # None → да в staging/production
    # Bearer-токен для /metrics; без него /metrics закрыт в staging/production.
    metrics_token: SecretStr | None = None
    rate_limit_enabled: bool = True

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator("database_url", "direct_database_url", mode="before")
    @classmethod
    def _asyncpg_scheme(cls, v: object) -> object:
        """Строку из Supabase можно вставить как есть, см. `normalize_db_url`."""
        if isinstance(v, str):
            return normalize_db_url(v)
        return v

    @field_validator("admin_telegram_ids", mode="before")
    @classmethod
    def _split_admins(cls, v: object) -> object:
        if isinstance(v, str):
            return [int(x) for x in re.split(r"[,\s]+", v) if x.strip()]
        return v

    @field_validator("db_set_role", mode="before")
    @classmethod
    def _empty_role(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("field_encryption_keys", mode="before")
    @classmethod
    def _split_keys(cls, v: object) -> object:
        if isinstance(v, str):
            return [k.strip() for k in v.split(",") if k.strip()]
        return v

    @field_validator("cors_origins")
    @classmethod
    def _no_wildcard(cls, v: list[str]) -> list[str]:
        if "*" in v:
            raise ValueError("CORS_ORIGINS: '*' запрещён, перечислите домены явно")
        return v

    @property
    def is_production(self) -> bool:
        return self.env is Environment.production

    @property
    def is_deployed(self) -> bool:
        return self.env in (Environment.staging, Environment.production)

    @property
    def docs_enabled(self) -> bool:
        return self.enable_docs if self.enable_docs is not None else not self.is_production

    @property
    def ssl_required(self) -> bool:
        return self.db_ssl_required if self.db_ssl_required is not None else self.is_deployed

    @property
    def encryption_keys(self) -> list[str]:
        if self.field_encryption_keys:
            return [k.get_secret_value() for k in self.field_encryption_keys]
        # Только для разработки и тестов: фиксированный ключ (в staging/production запрещено валидатором).
        return ["ZGV2LW9ubHkta2V5LWRvLW5vdC11c2UtaW4tcHJvZCE="]

    @property
    def telegram_setup(self) -> bool:
        if self.telegram_setup_on_start is not None:
            return self.telegram_setup_on_start
        return self.is_deployed and self.telegram_bot_token is not None

    @property
    def migrations_database_url(self) -> str:
        return str(self.direct_database_url or self.database_url)

    @model_validator(mode="after")
    def _check_deployed(self) -> Self:
        if not self.is_deployed:
            return self
        problems: list[str] = []
        if self.telegram_webhook_secret is None and self.jwt_secret is not None:
            # Не задан отдельно — выводим из JWT_SECRET (HMAC): 43 символа [A-Za-z0-9_-], в логи не попадает.
            digest = hmac.new(
                self.jwt_secret.get_secret_value().encode(), b"telegram-webhook-secret", hashlib.sha256
            ).digest()
            self.telegram_webhook_secret = SecretStr(base64.urlsafe_b64encode(digest).decode().rstrip("="))
        required: dict[str, object] = {
            "OPENAI_API_KEY": self.openai_api_key,
            "TELEGRAM_BOT_TOKEN": self.telegram_bot_token,
            "TELEGRAM_WEBHOOK_SECRET": self.telegram_webhook_secret,
            "JWT_SECRET": self.jwt_secret,
            "SUPABASE_URL": self.supabase_url,
            "SUPABASE_SERVICE_KEY": self.supabase_service_key,
            "DIRECT_DATABASE_URL": self.direct_database_url,
        }
        problems += [f"{name} не задан" for name, value in required.items() if not value]
        if not self.field_encryption_keys:
            problems.append("FIELD_ENCRYPTION_KEYS не задан")
        if not self.bot_username:
            problems.append("BOT_USERNAME не задан")
        if self.public_base_url.scheme != "https":
            problems.append("PUBLIC_BASE_URL должен быть https")
        secrets_to_check = (("JWT_SECRET", self.jwt_secret), ("TELEGRAM_WEBHOOK_SECRET", self.telegram_webhook_secret))
        for name, secret in secrets_to_check:
            if secret is not None and len(secret.get_secret_value()) < MIN_SECRET_LEN:
                problems.append(f"{name} короче {MIN_SECRET_LEN} символов")
        hook = self.telegram_webhook_secret
        if hook is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", hook.get_secret_value()):
            problems.append("TELEGRAM_WEBHOOK_SECRET: только A-Z, a-z, 0-9, _ и - (требование Telegram)")
        if self.seed_demo and self.is_production:
            problems.append("SEED_DEMO запрещён в production")
        if problems:
            raise ValueError("Небезопасное окружение: " + "; ".join(problems))
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
