"""Add organization_code, account_code, warehouse_code to document_uploads

Revision ID: a3b2c1d4e5f6
Revises: f7240fd71ab7
Create Date: 2025-11-25 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3b2c1d4e5f6'
down_revision: Union[str, Sequence[str], None] = 'f7240fd71ab7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('document_uploads', sa.Column('organization_code', sa.Text(), nullable=True))
    op.add_column('document_uploads', sa.Column('account_code', sa.Text(), nullable=True))
    op.add_column('document_uploads', sa.Column('warehouse_code', sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('document_uploads', 'warehouse_code')
    op.drop_column('document_uploads', 'account_code')
    op.drop_column('document_uploads', 'organization_code')
