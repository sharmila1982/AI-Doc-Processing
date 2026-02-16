"""merge heads

Revision ID: 3c45483a661e
Revises: b5d6e7f8a9c0, g0a1b2c3d4e5
Create Date: 2026-02-04 21:32:56.475947

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3c45483a661e'
down_revision: Union[str, Sequence[str], None] = ('b5d6e7f8a9c0', 'g0a1b2c3d4e5')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
