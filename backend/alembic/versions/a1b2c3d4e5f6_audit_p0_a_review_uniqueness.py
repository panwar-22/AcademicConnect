"""audit_p0_a_review_uniqueness

Revision ID: a1b2c3d4e5f6
Revises: ab83a13c90a5
Create Date: 2026-12-27 18:45:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "ab83a13c90a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for source in ("application_id", "invitation_id"):
        for subject in ("expert_profile_id", "organization_id"):
            op.create_index(
                f"uq_reviews_{source}_{subject}",
                "reviews",
                [source, subject],
                unique=True,
                postgresql_where=sa.text(
                    f"{source} IS NOT NULL AND {subject} IS NOT NULL AND deleted_at IS NULL"
                ),
            )


def downgrade() -> None:
    for source in ("application_id", "invitation_id"):
        for subject in ("expert_profile_id", "organization_id"):
            op.drop_index(
                f"uq_reviews_{source}_{subject}",
                table_name="reviews",
                postgresql_where=sa.text(
                    f"{source} IS NOT NULL AND {subject} IS NOT NULL AND deleted_at IS NULL"
                ),
            )
