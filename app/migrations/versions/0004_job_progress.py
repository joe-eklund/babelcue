"""how far a running job is, and how fast it reads"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('job', sa.Column('progress', JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column('job', 'progress')
