"""Голос озвучки семьи (ElevenLabs).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05

Идемпотентно (IF NOT EXISTS): одно время эта миграция шла под номером 0005,
и база на Railway могла уже получить колонку.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE families ADD COLUMN IF NOT EXISTS voice VARCHAR(20)")


def downgrade() -> None:
    op.execute("ALTER TABLE families DROP COLUMN IF EXISTS voice")
