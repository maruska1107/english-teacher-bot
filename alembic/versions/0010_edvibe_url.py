"""Store an optional Edvibe assignment link with published homework.

Revision ID: 0010_edvibe_url
Revises: 0009_group_invite
"""

import sqlalchemy as sa

from alembic import op

revision = "0010_edvibe_url"
down_revision = "0009_group_invite"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("student_homework", sa.Column("edvibe_url", sa.String(2048), nullable=True))


def downgrade() -> None:
    op.drop_column("student_homework", "edvibe_url")
