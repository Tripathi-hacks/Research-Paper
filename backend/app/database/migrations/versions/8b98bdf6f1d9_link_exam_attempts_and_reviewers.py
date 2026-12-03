"""link exam attempts and reviewers

Revision ID: 8b98bdf6f1d9
Revises: 78eac0e8149c
Create Date: 2026-12-03 16:39:14.517196
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '8b98bdf6f1d9'
down_revision: Union[str, None] = '78eac0e8149c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    orphan_exam_ids = bind.execute(
        sa.text(
            "SELECT DISTINCT attempts.exam_id "
            "FROM exam_attempts AS attempts "
            "LEFT JOIN exams ON exams.id = attempts.exam_id "
            "WHERE exams.id IS NULL"
        )
    ).scalars().all()
    orphan_reviewer_ids = bind.execute(
        sa.text(
            "SELECT DISTINCT reviews.reviewer_id "
            "FROM proctoring_reviews AS reviews "
            "LEFT JOIN users ON users.id = reviews.reviewer_id "
            "WHERE users.id IS NULL"
        )
    ).scalars().all()
    if orphan_exam_ids or orphan_reviewer_ids:
        raise RuntimeError(
            "Cannot add proctoring foreign keys while orphaned rows exist. "
            f"Missing exam IDs: {orphan_exam_ids}; missing reviewer IDs: {orphan_reviewer_ids}."
        )

    with op.batch_alter_table("exam_attempts") as batch:
        batch.create_foreign_key(
            "fk_exam_attempts_exam_id_exams",
            "exams",
            ["exam_id"],
            ["id"],
            ondelete="RESTRICT",
        )
    with op.batch_alter_table("proctoring_reviews") as batch:
        batch.create_foreign_key(
            "fk_proctoring_reviews_reviewer_id_users",
            "users",
            ["reviewer_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("proctoring_reviews") as batch:
        batch.drop_constraint("fk_proctoring_reviews_reviewer_id_users", type_="foreignkey")
    with op.batch_alter_table("exam_attempts") as batch:
        batch.drop_constraint("fk_exam_attempts_exam_id_exams", type_="foreignkey")
