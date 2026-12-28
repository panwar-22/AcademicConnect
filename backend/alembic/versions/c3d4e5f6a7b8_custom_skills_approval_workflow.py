"""custom_skills_approval_workflow

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-28 14:15:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("skills", sa.Column("normalized_name", sa.String(length=120), nullable=True))
    op.execute(
        "UPDATE skills SET normalized_name = lower(regexp_replace(trim(name), '\\s+', ' ', 'g'))"
    )
    op.alter_column("skills", "normalized_name", nullable=False)
    op.create_index("uq_skills_normalized_name", "skills", ["normalized_name"], unique=True)

    op.add_column(
        "skills",
        sa.Column("status", sa.String(length=24), server_default="APPROVED", nullable=False),
    )
    op.create_check_constraint(
        "ck_skills_status",
        "skills",
        "status IN ('PENDING', 'APPROVED', 'REJECTED')",
    )
    op.add_column("skills", sa.Column("suggested_by_user_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_skills_suggested_by_user_id",
        "skills",
        "users",
        ["suggested_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_skills_suggested_by_user_id", "skills", ["suggested_by_user_id"], unique=False)
    op.add_column("skills", sa.Column("reviewed_by_user_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_skills_reviewed_by_user_id",
        "skills",
        "users",
        ["reviewed_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("skills", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("skills", sa.Column("review_note", sa.Text(), nullable=True))
    op.create_index("ix_skills_status_created", "skills", ["status", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_skills_status_created", table_name="skills")
    op.drop_column("skills", "review_note")
    op.drop_column("skills", "reviewed_at")
    op.drop_constraint("fk_skills_reviewed_by_user_id", "skills", type_="foreignkey")
    op.drop_column("skills", "reviewed_by_user_id")
    op.drop_index("ix_skills_suggested_by_user_id", table_name="skills")
    op.drop_constraint("fk_skills_suggested_by_user_id", "skills", type_="foreignkey")
    op.drop_column("skills", "suggested_by_user_id")
    op.drop_constraint("ck_skills_status", "skills", type_="check")
    op.drop_column("skills", "status")
    op.drop_index("uq_skills_normalized_name", table_name="skills")
    op.drop_column("skills", "normalized_name")
