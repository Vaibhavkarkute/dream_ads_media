"""Track verified phone numbers for password and OTP login policies.

Revision ID: 005_phone_verification
Revises: 004_campaign_order_requests
"""

from alembic import op
import sqlalchemy as sa

revision = "005_phone_verification"
down_revision = "004_campaign_order_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {item["name"] for item in sa.inspect(bind).get_columns("users")}
    if "is_phone_verified" not in columns:
        op.add_column("users", sa.Column("is_phone_verified", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    bind = op.get_bind()
    columns = {item["name"] for item in sa.inspect(bind).get_columns("users")}
    if "is_phone_verified" in columns:
        op.drop_column("users", "is_phone_verified")
