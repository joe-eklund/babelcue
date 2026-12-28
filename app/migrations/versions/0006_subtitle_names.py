"""subtitle files with another name than the video"""

import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ('subtitle_track', 'media_file', 'title_rollup'):
        op.add_column(table, sa.Column(
            'other_name', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('media_file', sa.Column(
        'unclear_subtitles', sa.ARRAY(sa.Text()), server_default=sa.text("'{}'"),
        nullable=False))


def downgrade() -> None:
    op.drop_column('media_file', 'unclear_subtitles')
    for table in ('title_rollup', 'media_file', 'subtitle_track'):
        op.drop_column(table, 'other_name')
