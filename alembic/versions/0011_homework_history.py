"""Preserve student homework as new lessons are published.

Revision ID: 0011_homework_history
Revises: 0010_edvibe_url
"""

import sqlalchemy as sa

from alembic import op

revision = "0011_homework_history"
down_revision = "0010_edvibe_url"
branch_labels = None
depends_on = None

recent_slot = sa.text("slot IN ('current', 'previous')")


def upgrade() -> None:
    op.drop_constraint("uq_student_homework_student_slot", "student_homework", type_="unique")
    op.create_index(
        "uq_student_homework_recent_slot", "student_homework", ["student_id", "slot"],
        unique=True, postgresql_where=recent_slot,
    )
    op.execute("UPDATE student_homework SET slot = 'archived' WHERE slot LIKE 'archived-%'")
    # The sent draft is retained for older reviews. Group recipients were not recorded
    # once their personal snapshots expired, so only restore identifiable individual assignments.
    op.execute(sa.text("""
        INSERT INTO student_homework (
            student_id, learning_profile_id, lesson_id, slot, lesson_date_label,
            summary_text, wins_text, focus_text, homework_items, edvibe_url, new_cards_count,
            created_at, updated_at
        )
        SELECT
            member.student_id, lesson.learning_profile_id, lesson.id, 'archived',
            to_char(COALESCE(lesson.started_at, lesson.created_at), 'DD.MM.YYYY'),
            COALESCE(lesson.review_draft ->> 'summary_text', ''),
            COALESCE(lesson.review_draft ->> 'wins_text', ''),
            COALESCE(lesson.review_draft ->> 'focus_text', ''),
            lesson.review_draft -> 'homework_items',
            lesson.review_draft ->> 'edvibe_url',
            (SELECT COUNT(*) FROM vocabulary_cards AS card
                WHERE card.lesson_id = lesson.id AND card.status = 'published'),
            lesson.published_at, lesson.published_at
        FROM lessons AS lesson
        JOIN learning_profiles AS profile
             ON profile.id = lesson.learning_profile_id AND profile.teacher_user_id = lesson.teacher_user_id
        JOIN learning_profile_members AS member ON member.learning_profile_id = profile.id
        JOIN students AS student ON student.id = member.student_id AND student.teacher_user_id = lesson.teacher_user_id
        WHERE profile.profile_type = 'individual'
          AND lesson.published_at IS NOT NULL
          AND json_typeof(lesson.review_draft -> 'homework_items') = 'array'
          AND member.created_at <= lesson.published_at
          AND NOT EXISTS (
              SELECT 1 FROM learning_profile_members AS other
              WHERE other.learning_profile_id = profile.id AND other.id <> member.id
          )
          AND NOT EXISTS (
              SELECT 1 FROM student_homework AS saved
              WHERE saved.student_id = member.student_id AND saved.lesson_id = lesson.id
          )
    """))


def downgrade() -> None:
    op.execute("UPDATE student_homework SET slot = 'archived-' || id WHERE slot = 'archived'")
    op.drop_index("uq_student_homework_recent_slot", table_name="student_homework")
    op.create_unique_constraint("uq_student_homework_student_slot", "student_homework", ["student_id", "slot"])
