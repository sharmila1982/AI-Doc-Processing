"""Add customer_order_id to document_orders

Revision ID: b4c3d2e1f0a9
Revises: a3b2c1d4e5f6
Create Date: 2025-11-25 12:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4c3d2e1f0a9'
down_revision: Union[str, Sequence[str], None] = 'a3b2c1d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('document_orders', sa.Column('customer_order_id', sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('document_orders', 'customer_order_id')
