"""Add quote checkout and staff payment review to campaign requests.

Revision ID: 008_campaign_checkout_review
Revises: 007_public_enquiries
"""
from alembic import op
import sqlalchemy as sa

revision = "008_campaign_checkout_review"
down_revision = "007_public_enquiries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "campaign_order_requests" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("campaign_order_requests")}
    check_constraints = {
        constraint["name"]
        for constraint in inspector.get_check_constraints("campaign_order_requests")
    }
    foreign_keys = {
        foreign_key["name"]
        for foreign_key in inspector.get_foreign_keys("campaign_order_requests")
    }
    with op.batch_alter_table("campaign_order_requests") as batch:
        if "final_total_inr" not in columns:
            batch.add_column(sa.Column("final_total_inr", sa.Numeric(14, 2), nullable=True))
        if "payment_method" not in columns:
            batch.add_column(sa.Column("payment_method", sa.String(24), nullable=True))
        if "payment_status" not in columns:
            batch.add_column(sa.Column("payment_status", sa.String(24), nullable=False, server_default="NOT_STARTED"))
        if "payment_reference" not in columns:
            batch.add_column(sa.Column("payment_reference", sa.String(128), nullable=True))
        if "payment_review_note" not in columns:
            batch.add_column(sa.Column("payment_review_note", sa.Text(), nullable=True))
        if "payment_submitted_at" not in columns:
            batch.add_column(sa.Column("payment_submitted_at", sa.DateTime(), nullable=True))
        if "payment_verified_at" not in columns:
            batch.add_column(sa.Column("payment_verified_at", sa.DateTime(), nullable=True))
        if "payment_verified_by_user_id" not in columns:
            batch.add_column(sa.Column("payment_verified_by_user_id", sa.Integer(), nullable=True))
        if "fk_campaign_order_payment_verified_by" not in foreign_keys:
            batch.create_foreign_key("fk_campaign_order_payment_verified_by", "users", ["payment_verified_by_user_id"], ["id"])
        if "ck_campaign_order_status" in check_constraints:
            batch.drop_constraint("ck_campaign_order_status", type_="check")
        batch.create_check_constraint(
            "ck_campaign_order_status",
            "status IN ('REQUEST_RECEIVED', 'IN_REVIEW', 'QUOTATION_SENT', 'PAYMENT_REVIEW', 'PAYMENT_VERIFIED', 'DECLINED', 'CANCELLED')",
        )
        if "ck_campaign_order_payment_status" not in check_constraints:
            batch.create_check_constraint(
                "ck_campaign_order_payment_status",
                "payment_status IN ('NOT_STARTED', 'PENDING_REVIEW', 'VERIFIED', 'REJECTED')",
            )


def downgrade() -> None:
    # Move rows back into a status accepted by the previous constraint before
    # removing the newer payment-review states.
    op.execute(
        "UPDATE campaign_order_requests SET status = 'QUOTATION_SENT' "
        "WHERE status IN ('PAYMENT_REVIEW', 'PAYMENT_VERIFIED')"
    )
    with op.batch_alter_table("campaign_order_requests") as batch:
        batch.drop_constraint("ck_campaign_order_payment_status", type_="check")
        batch.drop_constraint("ck_campaign_order_status", type_="check")
        batch.drop_constraint("fk_campaign_order_payment_verified_by", type_="foreignkey")
        batch.create_check_constraint(
            "ck_campaign_order_status",
            "status IN ('REQUEST_RECEIVED', 'IN_REVIEW', 'QUOTATION_SENT', 'DECLINED', 'CANCELLED')",
        )
        for name in ("payment_verified_by_user_id", "payment_verified_at", "payment_submitted_at", "payment_review_note", "payment_reference", "payment_status", "payment_method", "final_total_inr"):
            batch.drop_column(name)
