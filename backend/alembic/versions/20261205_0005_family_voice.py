"""Голос озвучки семьи (ElevenLabs).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05

Идемпотентно: эта миграция одно время шла под номером 0004 параллельно с
0004_owner_can_set_app_role. База, которая успела записать «0004» от неё, не получила
GRANT из той миграции, поэтому он повторяется здесь (повторный GRANT безвреден).
"""

import importlib.util
from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _role_migration():  # type: ignore[no-untyped-def]
    path = Path(__file__).with_name("20261205_0004_owner_can_set_app_role.py")
    spec = importlib.util.spec_from_file_location("_m0004_role", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"нет миграции {path.name}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def upgrade() -> None:
    op.execute("ALTER TABLE families ADD COLUMN IF NOT EXISTS voice VARCHAR(20)")
    _role_migration().upgrade()


def downgrade() -> None:
    op.execute("ALTER TABLE families DROP COLUMN IF EXISTS voice")
