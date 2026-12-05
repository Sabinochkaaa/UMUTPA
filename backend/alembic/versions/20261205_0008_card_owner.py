"""Своя карточка родственника: каждый сам записывает кружок для «Кто это?».

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE people_cards ADD COLUMN IF NOT EXISTS relative_id BIGINT "
               "REFERENCES relatives(id) ON DELETE SET NULL")
    op.execute("""
        DO $$ BEGIN
            ALTER TABLE people_cards ADD CONSTRAINT uq_people_cards_relative_id UNIQUE (relative_id);
        EXCEPTION WHEN duplicate_object OR duplicate_table THEN NULL;
        END $$;
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE people_cards DROP CONSTRAINT IF EXISTS uq_people_cards_relative_id")
    op.execute("ALTER TABLE people_cards DROP COLUMN IF EXISTS relative_id")
