"""Почта родственника (вход и уведомления), видео-кружок на карточке, канал оповещения.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE relatives ADD COLUMN IF NOT EXISTS email TEXT")
    op.execute("ALTER TABLE relatives ADD COLUMN IF NOT EXISTS email_hash VARCHAR(64)")
    op.execute("""
        DO $$ BEGIN
            ALTER TABLE relatives ADD CONSTRAINT uq_relatives_email_hash UNIQUE (email_hash);
        EXCEPTION WHEN duplicate_object OR duplicate_table THEN NULL;
        END $$""")
    op.execute("ALTER TABLE people_cards ADD COLUMN IF NOT EXISTS video_key TEXT")
    op.execute("ALTER TABLE notifications ADD COLUMN IF NOT EXISTS channel VARCHAR(10) NOT NULL DEFAULT 'tg'")
    op.execute("ALTER TABLE notifications ALTER COLUMN chat_id DROP NOT NULL")


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE chat_id IS NULL")
    op.execute("ALTER TABLE notifications ALTER COLUMN chat_id SET NOT NULL")
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS channel")
    op.execute("ALTER TABLE people_cards DROP COLUMN IF EXISTS video_key")
    op.execute("ALTER TABLE relatives DROP CONSTRAINT IF EXISTS uq_relatives_email_hash")
    op.execute("ALTER TABLE relatives DROP COLUMN IF EXISTS email_hash")
    op.execute("ALTER TABLE relatives DROP COLUMN IF EXISTS email")
