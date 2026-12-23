"""phase4_fts_gin_indexes

Revision ID: 95a7c4b70db2
Revises: 4f9daa213825
Create Date: 2026-12-22 17:55:30
"""
from typing import Sequence, Union

from alembic import op

revision: str = "95a7c4b70db2"
down_revision: Union[str, None] = "4f9daa213825"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX ix_expert_profiles_fts ON expert_profiles
        USING GIN (
            to_tsvector(
                'english',
                coalesce(headline, '') || ' ' ||
                coalesce(bio, '') || ' ' ||
                coalesce(qualification, '') || ' ' ||
                coalesce(current_organization, '') || ' ' ||
                coalesce(city, '') || ' ' ||
                coalesce(state, '')
            )
        )
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX ix_requirements_fts ON requirements
        USING GIN (
            to_tsvector(
                'english',
                coalesce(title, '') || ' ' ||
                coalesce(subject, '') || ' ' ||
                coalesce(description, '') || ' ' ||
                coalesce(qualification_required, '') || ' ' ||
                coalesce(city, '') || ' ' ||
                coalesce(state, '')
            )
        )
        WHERE deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_requirements_fts")
    op.execute("DROP INDEX IF EXISTS ix_expert_profiles_fts")
