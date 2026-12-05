"""Карта: где близкий, домашняя зона и тревога, если он вышел за неё; заряд телефона.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BYPASS = "current_setting('app.bypass_rls', true) = 'on'"
FAMILY = "nullif(current_setting('app.family_id', true), '')::bigint"


def upgrade() -> None:
    op.execute("ALTER TABLE families ADD COLUMN IF NOT EXISTS geo_enabled BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE families ADD COLUMN IF NOT EXISTS geo_home TEXT")
    op.execute("ALTER TABLE families ADD COLUMN IF NOT EXISTS geo_radius INTEGER NOT NULL DEFAULT 300")
    op.execute("ALTER TABLE families ADD COLUMN IF NOT EXISTS geo_alerted BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE families ADD COLUMN IF NOT EXISTS battery_alerted BOOLEAN NOT NULL DEFAULT false")
    op.create_table(
        "locations",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("family_id", sa.BigInteger(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("point", sa.Text(), nullable=False),
        sa.Column("battery", sa.SmallInteger(), nullable=True),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"], name=op.f("fk_locations_family_id_families"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_locations")),
    )
    op.create_index("ix_locations_family_at", "locations", ["family_id", "at"], unique=False)
    op.execute("ALTER TABLE locations ENABLE ROW LEVEL SECURITY")
    op.execute(f"""
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backend') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON locations TO app_backend;
        GRANT USAGE, SELECT ON SEQUENCE locations_id_seq TO app_backend;
        CREATE POLICY family_isolation ON locations FOR ALL TO app_backend
          USING ({BYPASS} OR family_id = {FAMILY}) WITH CHECK ({BYPASS} OR family_id = {FAMILY});
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.drop_index("ix_locations_family_at", table_name="locations")
    op.drop_table("locations")
    for col in ("battery_alerted", "geo_alerted", "geo_radius", "geo_home", "geo_enabled"):
        op.execute(f"ALTER TABLE families DROP COLUMN IF EXISTS {col}")
