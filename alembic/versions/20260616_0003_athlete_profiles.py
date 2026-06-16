"""add athlete profiles

Revision ID: 20260616_0003
Revises: 20260616_0002
Create Date: 2026-06-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260616_0003"
down_revision: str | None = "20260616_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "athlete_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("goal", sa.String(length=120), nullable=False),
        sa.Column("level", sa.String(length=80), nullable=False),
        sa.Column("days_per_week", sa.Integer(), nullable=False),
        sa.Column("equipment", sa.String(length=160), nullable=False),
        sa.Column("injuries", sa.Text()),
        sa.Column("preferences", sa.JSON()),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("athlete_profiles")

