"""sold out days

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-30 21:26:23.364161
"""

import sqlalchemy as sa

from alembic import op


revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('sales', sa.Column('sold_out', sa.Boolean(), server_default=sa.text('false'), nullable=False))


def downgrade() -> None:
    op.drop_column('sales', 'sold_out')
