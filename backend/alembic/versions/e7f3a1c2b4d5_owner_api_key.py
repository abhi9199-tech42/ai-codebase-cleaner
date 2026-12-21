"""add owner_api_key to projects and patches for per-resource authorization

Revision ID: e7f3a1c2b4d5
Revises: 9a1c3d7e2b10
Create Date: 2026-12-20 10:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'e7f3a1c2b4d5'
down_revision: Union[str, Sequence[str], None] = '9a1c3d7e2b10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('projects') as batch_op:
        batch_op.add_column(sa.Column('owner_api_key', sa.String(length=255), nullable=True, index=True))

    with op.batch_alter_table('patches') as batch_op:
        batch_op.add_column(sa.Column('owner_api_key', sa.String(length=255), nullable=True, index=True))


def downgrade() -> None:
    with op.batch_alter_table('projects') as batch_op:
        batch_op.drop_column('owner_api_key')

    with op.batch_alter_table('patches') as batch_op:
        batch_op.drop_column('owner_api_key')
