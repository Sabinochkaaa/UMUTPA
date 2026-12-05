"""Агент-собеседник: вопросы близкого и ответы (текст зашифрован), с RLS.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BYPASS = "current_setting('app.bypass_rls', true) = 'on'"
FAMILY = "nullif(current_setting('app.family_id', true), '')::bigint"


def upgrade() -> None:
    op.create_table(
        "elder_talks",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("family_id", sa.BigInteger(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("mode", sa.String(length=10), nullable=False),
        sa.Column("said", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("topic", sa.String(length=20), nullable=False),
        sa.Column("known", sa.Boolean(), nullable=False),
        sa.Column("distress", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"], name=op.f("fk_elder_talks_family_id_families"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_elder_talks")),
    )
    op.create_index("ix_elder_talks_family_at", "elder_talks", ["family_id", "at"], unique=False)
    op.execute("ALTER TABLE elder_talks ENABLE ROW LEVEL SECURITY")
    op.execute(f"""
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backend') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON elder_talks TO app_backend;
        GRANT USAGE, SELECT ON SEQUENCE elder_talks_id_seq TO app_backend;
        CREATE POLICY family_isolation ON elder_talks FOR ALL TO app_backend
          USING ({BYPASS} OR family_id = {FAMILY}) WITH CHECK ({BYPASS} OR family_id = {FAMILY});
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.drop_index("ix_elder_talks_family_at", table_name="elder_talks")
    op.drop_table("elder_talks")
