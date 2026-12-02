"""Persist customer campaign order requests.

Revision ID: 004_campaign_order_requests
Revises: 003_auth_queue_and_compliance
"""
from alembic import op
import sqlalchemy as sa

revision = "004_campaign_order_requests"
down_revision = "003_auth_queue_and_compliance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "campaign_order_requests" in sa.inspect(bind).get_table_names():
        return

    op.create_table(
        "campaign_order_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.String(length=32), nullable=False),
        sa.Column("customer_subject", sa.String(length=255), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="REQUEST_RECEIVED"),
        sa.Column("items_snapshot", sa.JSON(), nullable=False),
        sa.Column("pricing_snapshot", sa.JSON(), nullable=False),
        sa.Column("total_inr", sa.Numeric(14, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("order_id", name="uq_campaign_order_id"),
        sa.UniqueConstraint(
            "customer_subject", "idempotency_key", name="uq_campaign_order_customer_idempotency"
        ),
        sa.CheckConstraint("end_date >= start_date", name="ck_campaign_order_dates"),
        sa.CheckConstraint(
            "status IN ('REQUEST_RECEIVED', 'IN_REVIEW', 'QUOTATION_SENT', 'DECLINED', 'CANCELLED')",
            name="ck_campaign_order_status",
        ),
    )
    op.create_index("ix_campaign_order_customer", "campaign_order_requests", ["customer_subject"])
    op.create_index("ix_campaign_order_start_date", "campaign_order_requests", ["start_date"])
    op.create_index("ix_campaign_order_end_date", "campaign_order_requests", ["end_date"])
    op.create_index("ix_campaign_order_status", "campaign_order_requests", ["status"])
    op.create_index(
        "ix_campaign_order_customer_created", "campaign_order_requests", ["customer_subject", "created_at"]
    )


def downgrade() -> None:
    bind = op.get_bind()
    if "campaign_order_requests" not in sa.inspect(bind).get_table_names():
        return
    op.drop_index("ix_campaign_order_customer_created", table_name="campaign_order_requests")
    op.drop_index("ix_campaign_order_status", table_name="campaign_order_requests")
    op.drop_index("ix_campaign_order_end_date", table_name="campaign_order_requests")
    op.drop_index("ix_campaign_order_start_date", table_name="campaign_order_requests")
    op.drop_index("ix_campaign_order_customer", table_name="campaign_order_requests")
    op.drop_table("campaign_order_requests")
