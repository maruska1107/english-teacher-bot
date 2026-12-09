"""Store a revocable invitation for each learning group.

Revision ID: 0009_group_invite
Revises: 0008_lesson_review_state
"""

import sqlalchemy as sa

from alembic import op

revision = "0009_group_invite"
down_revision = "0008_lesson_review_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("learning_profiles", sa.Column("group_invite_nonce", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("learning_profiles", "group_invite_nonce")
