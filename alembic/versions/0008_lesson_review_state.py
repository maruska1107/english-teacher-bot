"""Keep publication and review data with the lesson.

Revision ID: 0008_lesson_review_state
Revises: 0007_student_homework
"""

import sqlalchemy as sa

from alembic import op

revision = "0008_lesson_review_state"
down_revision = "0007_student_homework"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lessons", sa.Column("started_at", sa.DateTime(timezone=True)))
    op.add_column("lessons", sa.Column("published_at", sa.DateTime(timezone=True)))
    op.add_column("lessons", sa.Column("review_draft", sa.JSON(none_as_null=True)))
    op.add_column(
        "lessons", sa.Column("legacy_review_unknown", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(sa.text("""
        UPDATE lessons
        SET published_at = (
            SELECT MIN(student_homework.created_at)
            FROM student_homework WHERE student_homework.lesson_id = lessons.id
        )
        WHERE EXISTS (SELECT 1 FROM student_homework WHERE student_homework.lesson_id = lessons.id)
    """))
    # Older homework may already have rotated out. Keep these records visible in history,
    # but do not put them back into the regular queue or send them without confirmation.
    op.execute(sa.text("""
        UPDATE lessons SET legacy_review_unknown = true
        WHERE published_at IS NULL
          AND EXISTS (SELECT 1 FROM lesson_analysis WHERE lesson_analysis.lesson_id = lessons.id)
          AND lessons.created_at < (
              SELECT MIN(retained.created_at) FROM lessons AS retained
              WHERE retained.learning_profile_id = lessons.learning_profile_id
                AND retained.published_at IS NOT NULL
          )
    """))


def downgrade() -> None:
    op.drop_column("lessons", "legacy_review_unknown")
    op.drop_column("lessons", "review_draft")
    op.drop_column("lessons", "published_at")
    op.drop_column("lessons", "started_at")
