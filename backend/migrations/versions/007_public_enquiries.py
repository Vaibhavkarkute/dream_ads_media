"""Add public, asset-linked enquiry and estimate snapshots.

Revision ID: 007_public_enquiries
Revises: 006_developer_control_plane
"""
from alembic import op
import sqlalchemy as sa

revision = "007_public_enquiries"
down_revision = "006_developer_control_plane"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {col['name'] for col in sa.inspect(op.get_bind()).get_columns('enquiries')}
    with op.batch_alter_table('enquiries') as batch:
        if 'asset_code' not in columns:
            batch.add_column(sa.Column('asset_code', sa.String(64), nullable=True))
        if 'requested_start' not in columns:
            batch.add_column(sa.Column('requested_start', sa.Date(), nullable=True))
        if 'requested_end' not in columns:
            batch.add_column(sa.Column('requested_end', sa.Date(), nullable=True))
        if 'estimate_total_inr' not in columns:
            batch.add_column(sa.Column('estimate_total_inr', sa.Numeric(14, 2), nullable=True))
        if 'estimate_snapshot' not in columns:
            batch.add_column(sa.Column('estimate_snapshot', sa.JSON(), nullable=True))
    indexes = {idx['name'] for idx in sa.inspect(op.get_bind()).get_indexes('enquiries')}
    if 'ix_enquiries_asset_code' not in indexes:
        op.create_index('ix_enquiries_asset_code', 'enquiries', ['asset_code'])


def downgrade() -> None:
    op.drop_index('ix_enquiries_asset_code', table_name='enquiries')
    with op.batch_alter_table('enquiries') as batch:
        for name in ('estimate_snapshot', 'estimate_total_inr', 'requested_end', 'requested_start', 'asset_code'):
            batch.drop_column(name)
