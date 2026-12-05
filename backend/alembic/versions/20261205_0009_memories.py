"""«Мен туралы / О себе»: альбомы и заметки о жизни близкого, их добавляют родственники.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BYPASS = "current_setting('app.bypass_rls', true) = 'on'"
FAMILY = "nullif(current_setting('app.family_id', true), '')::bigint"


def upgrade() -> None:
    op.create_table(
        "memories",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("family_id", sa.BigInteger(), nullable=False),
        sa.Column("relative_id", sa.BigInteger(), nullable=True),
        sa.Column("album", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("year", sa.SmallInteger(), nullable=True),
        sa.Column("photo_key", sa.Text(), nullable=True),
        sa.Column("audio_key", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"], name=op.f("fk_memories_family_id_families"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["relative_id"], ["relatives.id"], name=op.f("fk_memories_relative_id_relatives"),
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_memories")),
    )
    op.create_index("ix_memories_family_id", "memories", ["family_id"], unique=False)
    op.execute("ALTER TABLE memories ENABLE ROW LEVEL SECURITY")
    op.execute(f"""
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backend') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON memories TO app_backend;
        GRANT USAGE, SELECT ON SEQUENCE memories_id_seq TO app_backend;
        CREATE POLICY family_isolation ON memories FOR ALL TO app_backend
          USING ({BYPASS} OR family_id = {FAMILY}) WITH CHECK ({BYPASS} OR family_id = {FAMILY});
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.drop_index("ix_memories_family_id", table_name="memories")
    op.drop_table("memories")
