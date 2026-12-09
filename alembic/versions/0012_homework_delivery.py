"""Track Telegram homework notifications per student.

Revision ID: 0012_homework_delivery
Revises: 0011_homework_history
"""

import sqlalchemy as sa

from alembic import op

revision = "0012_homework_delivery"
down_revision = "0011_homework_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("student_homework", sa.Column("telegram_chat_id", sa.BigInteger()))
    op.add_column("student_homework", sa.Column("telegram_message_id", sa.BigInteger()))
    op.add_column("student_homework", sa.Column("telegram_delivery_status", sa.String(20)))


def downgrade() -> None:
    op.drop_column("student_homework", "telegram_delivery_status")
    op.drop_column("student_homework", "telegram_message_id")
    op.drop_column("student_homework", "telegram_chat_id")
