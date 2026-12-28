"""what each scan found"""

import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'scan_change',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('run_id', sa.Integer(),
                  sa.ForeignKey('scan_run.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.Text(), nullable=False),
        sa.Column('file_id', sa.Integer(), sa.ForeignKey('media_file.id', ondelete='CASCADE')),
        sa.Column('old_file_id', sa.Integer(),
                  sa.ForeignKey('media_file.id', ondelete='CASCADE')),
        sa.Column('status_before', sa.Text()),
        sa.Column('old_size', sa.BigInteger()),
        sa.Column('size', sa.BigInteger()),
        sa.Column('video_changed', sa.Boolean(), server_default=sa.text('false'),
                  nullable=False),
        sa.Column('subtitles', sa.Text()),
        sa.Column('root', sa.Text()),
        sa.Column('files', sa.Integer()),
    )
    op.create_index('ix_scan_change_run', 'scan_change', ['run_id', 'id'])
    op.create_index('ix_scan_change_file', 'scan_change', ['file_id', 'id'])
    op.create_index('ix_scan_change_old_file', 'scan_change', ['old_file_id'],
                    postgresql_where=sa.text('old_file_id IS NOT NULL'))


def downgrade() -> None:
    op.drop_table('scan_change')
