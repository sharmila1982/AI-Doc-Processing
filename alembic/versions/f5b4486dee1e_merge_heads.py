"""merge heads

Revision ID: f5b4486dee1e
Revises: b4c3d2e1f0a9, c9d0e1f2a3b4
Create Date: 2025-12-01 23:51:24.498406

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f5b4486dee1e'
down_revision: Union[str, Sequence[str], None] = ('b4c3d2e1f0a9', 'c9d0e1f2a3b4')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
