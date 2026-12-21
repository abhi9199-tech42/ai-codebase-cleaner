"""phase 3 patch evidence and characterisation tests

Revision ID: 9a1c3d7e2b10
Revises: 5f89322b4010
Create Date: 2026-12-19 08:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '9a1c3d7e2b10'
down_revision: Union[str, Sequence[str], None] = '5f89322b4010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('patches') as batch_op:
        batch_op.add_column(sa.Column('finding_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('changes', sa.JSON(), nullable=False, server_default='[]'))
        batch_op.add_column(sa.Column('risk_factors', sa.JSON(), nullable=False, server_default='{}'))
        batch_op.add_column(sa.Column('impact_report', sa.JSON(), nullable=False, server_default='{}'))
        batch_op.add_column(sa.Column('characterization_tests', sa.JSON(), nullable=False, server_default='{}'))
        batch_op.add_column(sa.Column('baseline_tests', sa.JSON(), nullable=False, server_default='{}'))
        batch_op.add_column(sa.Column('validation_report', sa.JSON(), nullable=False, server_default='{}'))
        batch_op.add_column(sa.Column('applied_in_sandbox', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.create_foreign_key('fk_patches_finding_id', 'findings', ['finding_id'], ['id'], ondelete='SET NULL')
        batch_op.create_index('ix_patches_finding_id', ['finding_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('patches') as batch_op:
        batch_op.drop_index('ix_patches_finding_id')
        batch_op.drop_constraint('fk_patches_finding_id', type_='foreignkey')
        batch_op.drop_column('applied_in_sandbox')
        batch_op.drop_column('validation_report')
        batch_op.drop_column('baseline_tests')
        batch_op.drop_column('characterization_tests')
        batch_op.drop_column('impact_report')
        batch_op.drop_column('risk_factors')
        batch_op.drop_column('changes')
        batch_op.drop_column('finding_id')
