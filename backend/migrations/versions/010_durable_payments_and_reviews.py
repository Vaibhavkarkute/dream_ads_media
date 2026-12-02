"""Durable payment ledger, GST document sequences, refunds/credit notes, login lockout and booking reviews.

Revision ID: 010_durable_payments_and_reviews
Revises: 009_enquiry_staff_attribution

Every step checks the live schema first: on a fresh database migration 001 already created these
columns and tables from the current models, and re-adding them would fail or duplicate constraints.
"""
from alembic import op
import sqlalchemy as sa

revision = "010_durable_payments_and_reviews"
down_revision = "009_enquiry_staff_attribution"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set[str]:
    return {index["name"] for index in sa.inspect(op.get_bind()).get_indexes(table)}


def _uniques(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    names = {constraint["name"] for constraint in inspector.get_unique_constraints(table)}
    return names | {index["name"] for index in inspector.get_indexes(table) if index.get("unique")}


def _index(name: str, table: str, columns: list[str]) -> None:
    if name not in _indexes(table):
        op.create_index(name, table, columns)


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())

    if "users" in tables:
        columns = _columns("users")
        with op.batch_alter_table("users") as batch:
            if "failed_login_attempts" not in columns:
                batch.add_column(sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"))
            if "locked_until" not in columns:
                batch.add_column(sa.Column("locked_until", sa.DateTime(), nullable=True))

    if "payments" in tables:
        columns = _columns("payments")
        with op.batch_alter_table("payments") as batch:
            batch.alter_column("razorpay_order_id", existing_type=sa.String(128), nullable=True)
            if "payment_method" not in columns:
                batch.add_column(sa.Column("payment_method", sa.String(24), nullable=True))
            if "provider_reference" not in columns:
                batch.add_column(sa.Column("provider_reference", sa.String(128), nullable=True))
            if "campaign_order_id" not in columns:
                batch.add_column(sa.Column("campaign_order_id", sa.String(32), nullable=True))
            if "verified_at" not in columns:
                batch.add_column(sa.Column("verified_at", sa.DateTime(), nullable=True))
            if "verified_by_user_id" not in columns:
                batch.add_column(sa.Column("verified_by_user_id", sa.Integer(), nullable=True))
                batch.create_foreign_key("fk_payments_verified_by", "users", ["verified_by_user_id"], ["id"])
        _index("ix_payments_campaign_order_id", "payments", ["campaign_order_id"])

    if "refunds" in tables:
        columns = _columns("refunds")
        with op.batch_alter_table("refunds") as batch:
            if "campaign_order_id" not in columns:
                batch.add_column(sa.Column("campaign_order_id", sa.String(32), nullable=True))
            if "credit_note_number" not in columns:
                batch.add_column(sa.Column("credit_note_number", sa.String(16), nullable=True))
                batch.create_unique_constraint("uq_refunds_credit_note_number", ["credit_note_number"])
            if "provider_reference" not in columns:
                batch.add_column(sa.Column("provider_reference", sa.String(128), nullable=True))
            if "requested_by_user_id" not in columns:
                batch.add_column(sa.Column("requested_by_user_id", sa.Integer(), nullable=True))
                batch.create_foreign_key("fk_refunds_requested_by", "users", ["requested_by_user_id"], ["id"])
            if "processed_by_user_id" not in columns:
                batch.add_column(sa.Column("processed_by_user_id", sa.Integer(), nullable=True))
                batch.create_foreign_key("fk_refunds_processed_by", "users", ["processed_by_user_id"], ["id"])
            if "processed_at" not in columns:
                batch.add_column(sa.Column("processed_at", sa.DateTime(), nullable=True))
        _index("ix_refunds_campaign_order_id", "refunds", ["campaign_order_id"])

    if "invoices" in tables:
        columns = _columns("invoices")
        with op.batch_alter_table("invoices") as batch:
            if "igst_amount" not in columns:
                batch.add_column(sa.Column("igst_amount", sa.Numeric(14, 2), nullable=False, server_default="0"))
            if "financial_year" not in columns:
                batch.add_column(sa.Column("financial_year", sa.String(16), nullable=True))
            if "place_of_supply_state_code" not in columns:
                batch.add_column(sa.Column("place_of_supply_state_code", sa.String(2), nullable=True))
            if "customer_gstin" not in columns:
                batch.add_column(sa.Column("customer_gstin", sa.String(15), nullable=True))
            if "supplier_gstin" not in columns:
                batch.add_column(sa.Column("supplier_gstin", sa.String(15), nullable=True))
            if "campaign_order_id" not in columns:
                batch.add_column(sa.Column("campaign_order_id", sa.String(32), nullable=True))
        if "uq_invoices_payment" not in _uniques("invoices"):
            with op.batch_alter_table("invoices") as batch:
                batch.create_unique_constraint("uq_invoices_payment", ["payment_id"])
        _index("ix_invoices_financial_year", "invoices", ["financial_year"])
        _index("ix_invoices_campaign_order_id", "invoices", ["campaign_order_id"])

    if "campaign_order_requests" in tables:
        columns = _columns("campaign_order_requests")
        with op.batch_alter_table("campaign_order_requests") as batch:
            if "place_of_supply_state_code" not in columns:
                batch.add_column(sa.Column("place_of_supply_state_code", sa.String(2), nullable=True))
            if "razorpay_order_id" not in columns:
                batch.add_column(sa.Column("razorpay_order_id", sa.String(64), nullable=True))
                batch.create_unique_constraint("uq_campaign_order_razorpay_order", ["razorpay_order_id"])
            if "razorpay_payment_id" not in columns:
                batch.add_column(sa.Column("razorpay_payment_id", sa.String(64), nullable=True))
                batch.create_unique_constraint("uq_campaign_order_razorpay_payment", ["razorpay_payment_id"])

    if "document_sequences" not in tables:
        op.create_table(
            "document_sequences",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("financial_year", sa.String(16), nullable=False),
            sa.Column("document_code", sa.String(8), nullable=False),
            sa.Column("last_value", sa.Integer(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("financial_year", "document_code", name="uq_document_sequence_fy_code"),
        )

    if "booking_reviews" not in tables:
        op.create_table(
            "booking_reviews",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("booking_id", sa.Integer(), sa.ForeignKey("bookings.id", ondelete="CASCADE", name="fk_booking_reviews_booking"), nullable=False),
            sa.Column("customer_id", sa.Integer(), sa.ForeignKey("users.id", name="fk_booking_reviews_customer"), nullable=False),
            sa.Column("asset_id", sa.Integer(), sa.ForeignKey("media_assets.id", name="fk_booking_reviews_asset"), nullable=False),
            sa.Column("rating", sa.Integer(), nullable=False),
            sa.Column("visibility_rating", sa.Integer(), nullable=False),
            sa.Column("mounting_quality_rating", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(120), nullable=False),
            sa.Column("comment", sa.Text(), nullable=False),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("moderation_note", sa.Text(), nullable=True),
            sa.Column("moderated_by_user_id", sa.Integer(), sa.ForeignKey("users.id", name="fk_booking_reviews_moderated_by"), nullable=True),
            sa.Column("vendor_reply", sa.Text(), nullable=True),
            sa.Column("vendor_replied_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("is_deleted", sa.Boolean(), nullable=False),
            sa.UniqueConstraint("booking_id", name="uq_booking_reviews_booking"),
            sa.CheckConstraint(
                "rating BETWEEN 1 AND 5 AND visibility_rating BETWEEN 1 AND 5 AND mounting_quality_rating BETWEEN 1 AND 5",
                name="ck_booking_reviews_ratings",
            ),
        )
        op.create_index("ix_booking_reviews_customer_id", "booking_reviews", ["customer_id"])
        op.create_index("ix_booking_reviews_asset_id", "booking_reviews", ["asset_id"])
        op.create_index("ix_booking_reviews_status", "booking_reviews", ["status"])


def downgrade() -> None:
    op.drop_table("booking_reviews")
    op.drop_table("document_sequences")
    with op.batch_alter_table("campaign_order_requests") as batch:
        batch.drop_constraint("uq_campaign_order_razorpay_payment", type_="unique")
        batch.drop_constraint("uq_campaign_order_razorpay_order", type_="unique")
        batch.drop_column("razorpay_payment_id")
        batch.drop_column("razorpay_order_id")
        batch.drop_column("place_of_supply_state_code")
    op.drop_index("ix_invoices_campaign_order_id", table_name="invoices")
    op.drop_index("ix_invoices_financial_year", table_name="invoices")
    with op.batch_alter_table("invoices") as batch:
        batch.drop_constraint("uq_invoices_payment", type_="unique")
        for column in ("campaign_order_id", "supplier_gstin", "customer_gstin", "place_of_supply_state_code", "financial_year", "igst_amount"):
            batch.drop_column(column)
    op.drop_index("ix_refunds_campaign_order_id", table_name="refunds")
    with op.batch_alter_table("refunds") as batch:
        batch.drop_constraint("fk_refunds_processed_by", type_="foreignkey")
        batch.drop_constraint("fk_refunds_requested_by", type_="foreignkey")
        batch.drop_constraint("uq_refunds_credit_note_number", type_="unique")
        for column in ("processed_at", "processed_by_user_id", "requested_by_user_id", "provider_reference", "credit_note_number", "campaign_order_id"):
            batch.drop_column(column)
    op.drop_index("ix_payments_campaign_order_id", table_name="payments")
    with op.batch_alter_table("payments") as batch:
        batch.drop_constraint("fk_payments_verified_by", type_="foreignkey")
        for column in ("verified_by_user_id", "verified_at", "campaign_order_id", "provider_reference", "payment_method"):
            batch.drop_column(column)
        batch.alter_column("razorpay_order_id", existing_type=sa.String(128), nullable=False)
    with op.batch_alter_table("users") as batch:
        batch.drop_column("locked_until")
        batch.drop_column("failed_login_attempts")
