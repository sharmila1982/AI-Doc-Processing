"""Add Timeout to DocumentOrderStatus ENUM

Revision ID: a1b2c3d4e5f6
Revises: f5b4486dee1e
Create Date: 2025-12-05 14:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = 'f5b4486dee1e'
branch_labels = None
depends_on = None

# Existing enum values before this migration
old_status_enum = (
    'Unverified', 'Accepted', 'Rejected', 'Completed',
    'Processing', 'Exception', 'Created', 'Discarded'
)

# New value to add
new_value = 'Timeout'


def upgrade() -> None:
    # PostgreSQL allows adding enum values via ALTER TYPE
    op.execute(f"ALTER TYPE documentorderstatus ADD VALUE IF NOT EXISTS '{new_value}'")
    op.add_column('document_orders', sa.Column('failure_reason', sa.Text(), nullable=True))

def downgrade() -> None:
    # To remove 'Timeout', we recreate the enum without this value

    # Enum without Timeout
    tmp_enum = postgresql.ENUM(*old_status_enum, name='documentorderstatus_tmp')
    tmp_enum.create(op.get_bind())

    # Alter column to temporary enum
    op.execute("""
        ALTER TABLE document_orders
        ALTER COLUMN status TYPE documentorderstatus_tmp
        USING status::text::documentorderstatus_tmp
    """)

    # Drop the original enum
    op.execute("DROP TYPE documentorderstatus")

    # Rename temp enum back
    op.execute("ALTER TYPE documentorderstatus_tmp RENAME TO documentorderstatus")
