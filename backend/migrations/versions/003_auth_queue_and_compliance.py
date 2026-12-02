"""Add persisted auth sessions, task failure records and compliance fields.

Revision ID: 003_auth_queue_and_compliance
Revises: 002_production_upgrade
"""
from alembic import op
import sqlalchemy as sa

revision = "003_auth_queue_and_compliance"
down_revision = "002_production_upgrade"
branch_labels = None
depends_on = None


def _columns(bind, table_name):
    return {column["name"] for column in sa.inspect(bind).get_columns(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    # 001 creates metadata dynamically, so these guards support both fresh installs
    # and databases which were already migrated through 002.
    if "media_assets" in tables:
        columns = _columns(bind, "media_assets")
        if "municipal_permit_expires_at" not in columns:
            op.add_column("media_assets", sa.Column("municipal_permit_expires_at", sa.Date(), nullable=True))
        if "structural_certificate_expires_at" not in columns:
            op.add_column("media_assets", sa.Column("structural_certificate_expires_at", sa.Date(), nullable=True))
        if "ix_media_assets_area_status" not in {idx["name"] for idx in inspector.get_indexes("media_assets")}:
            op.create_index("ix_media_assets_area_status", "media_assets", ["area_id", "verification_status"])

    if "invoices" in tables:
        columns = _columns(bind, "invoices")
        if "payment_status" not in columns:
            op.add_column(
                "invoices",
                sa.Column("payment_status", sa.String(32), nullable=False, server_default="Unpaid"),
            )
        indexes = {idx["name"] for idx in inspector.get_indexes("invoices")}
        if "ix_invoices_created_payment_status" not in indexes:
            op.create_index(
                "ix_invoices_created_payment_status", "invoices", ["created_at", "payment_status"]
            )

    if "bookings" in tables:
        indexes = {idx["name"] for idx in inspector.get_indexes("bookings")}
        if "ix_booking_asset_dates_status" not in indexes:
            op.create_index(
                "ix_booking_asset_dates_status", "bookings", ["asset_id", "start_date", "end_date", "status"]
            )

    if "user_sessions" not in tables:
        op.create_table(
            "user_sessions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("session_id", sa.String(64), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("portal_scope", sa.String(32), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.Column("last_seen_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_user_sessions_session_id", "user_sessions", ["session_id"], unique=True)
        op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
        op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])

    if "refresh_tokens" not in tables:
        op.create_table(
            "refresh_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("session_id", sa.String(64), sa.ForeignKey("user_sessions.session_id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("consumed_at", sa.DateTime(), nullable=True),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_refresh_tokens_session_id", "refresh_tokens", ["session_id"])
        op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"])

    if "otp_verifications" not in tables:
        op.create_table(
            "otp_verifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("destination_hash", sa.String(128), nullable=False),
            sa.Column("purpose", sa.String(32), nullable=False),
            sa.Column("code_hash", sa.String(128), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("consumed_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_otp_verifications_user_id", "otp_verifications", ["user_id"])
        op.create_index("ix_otp_verifications_destination_hash", "otp_verifications", ["destination_hash"])
        op.create_index("ix_otp_verifications_expires_at", "otp_verifications", ["expires_at"])
        op.create_index(
            "ix_otp_destination_purpose_created", "otp_verifications", ["destination_hash", "purpose", "created_at"]
        )

    if "role_permissions" not in tables:
        op.create_table(
            "role_permissions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
            sa.Column("permission_id", sa.Integer(), sa.ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
        )
        op.create_index("ix_role_permissions_role_id", "role_permissions", ["role_id"])
        op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])

    if "background_task_failures" not in tables:
        op.create_table(
            "background_task_failures",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("task_id", sa.String(128), nullable=False),
            sa.Column("task_name", sa.String(128), nullable=False),
            sa.Column("payload_json", sa.Text(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("resolved_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_background_task_failures_task_id", "background_task_failures", ["task_id"])
        op.create_index("ix_background_task_failures_task_name", "background_task_failures", ["task_name"])
        op.create_index("ix_background_task_failures_failed_at", "background_task_failures", ["failed_at"])

    if "webhook_events" not in tables:
        op.create_table(
            "webhook_events",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("provider", sa.String(32), nullable=False, server_default="razorpay"),
            sa.Column("event_id", sa.String(128), nullable=False, unique=True),
            sa.Column("payload_sha256", sa.String(64), nullable=False),
            sa.Column("status", sa.String(32), nullable=False, server_default="Received"),
            sa.Column("received_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("processed_at", sa.DateTime(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_webhook_events_provider", "webhook_events", ["provider"])
        op.create_index("ix_webhook_events_status", "webhook_events", ["status"])
        op.create_index("ix_webhook_events_received_at", "webhook_events", ["received_at"])

    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
        op.execute(
            """DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'bookings_no_active_overlap') THEN
                ALTER TABLE bookings ADD CONSTRAINT bookings_no_active_overlap
                EXCLUDE USING gist (
                    asset_id WITH =,
                    daterange(start_date, end_date, '[]') WITH &&
                ) WHERE (status IN ('Payment Pending', 'Confirmed', 'In Execution'));
            END IF;
            END $$;"""
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE bookings DROP CONSTRAINT IF EXISTS bookings_no_active_overlap")
    for table_name in (
        "webhook_events",
        "background_task_failures",
        "role_permissions",
        "otp_verifications",
        "refresh_tokens",
        "user_sessions",
    ):
        op.drop_table(table_name, if_exists=True)
    for table_name, column_name, index_name in (
        ("invoices", "payment_status", "ix_invoices_created_payment_status"),
        ("media_assets", "structural_certificate_expires_at", None),
        ("media_assets", "municipal_permit_expires_at", None),
    ):
        if table_name in sa.inspect(bind).get_table_names():
            if index_name and index_name in {idx["name"] for idx in sa.inspect(bind).get_indexes(table_name)}:
                op.drop_index(index_name, table_name=table_name)
            if column_name in _columns(bind, table_name):
                op.drop_column(table_name, column_name)
