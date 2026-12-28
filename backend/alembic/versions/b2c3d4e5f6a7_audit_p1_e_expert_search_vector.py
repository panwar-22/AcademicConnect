"""audit_p1_e_expert_search_vector

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-28 13:50:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import TSVECTOR


revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.add_column("expert_profiles", sa.Column("search_vector", TSVECTOR(), nullable=True))
    op.execute(
        """
        UPDATE expert_profiles p
        SET search_vector =
            setweight(
                to_tsvector('english', coalesce(u.full_name, '') || ' ' || coalesce(p.headline, '')),
                'A'
            )
            || setweight(
                to_tsvector(
                    'english',
                    coalesce(
                        (
                            SELECT string_agg(s.name, ' ')
                            FROM expert_skills es
                            JOIN skills s ON s.id = es.skill_id
                            WHERE es.expert_profile_id = p.id
                        ),
                        ''
                    ) || ' ' || coalesce(p.areas_of_expertise::text, '')
                ),
                'A'
            )
            || setweight(
                to_tsvector(
                    'english',
                    coalesce(p.bio, '') || ' ' ||
                    coalesce(p.qualification, '') || ' ' ||
                    coalesce(p.current_organization, '') || ' ' ||
                    coalesce(p.city, '') || ' ' ||
                    coalesce(p.state, '')
                ),
                'C'
            )
        FROM users u
        WHERE u.id = p.user_id
        """
    )
    op.execute("DROP INDEX IF EXISTS ix_expert_profiles_fts")
    op.create_index("ix_expert_search", "expert_profiles", ["search_vector"], postgresql_using="gin")
    op.execute("CREATE INDEX ix_users_name_trgm ON users USING gin (full_name gin_trgm_ops)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_users_name_trgm")
    op.drop_index("ix_expert_search", table_name="expert_profiles", postgresql_using="gin")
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
    op.drop_column("expert_profiles", "search_vector")
