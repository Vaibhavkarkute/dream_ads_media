"""Developer control plane, troubleshooting reports and campaign banners.

Revision ID: 006_developer_control_plane
Revises: 005_phone_verification
"""
from alembic import op
import sqlalchemy as sa

revision = "006_developer_control_plane"
down_revision = "005_phone_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "sales_banners" not in existing:
        op.create_table(
        "sales_banners",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("location", sa.String(180), nullable=False),
        sa.Column("image_url", sa.String(1024), nullable=False),
        sa.Column("target_url", sa.String(1024), nullable=True),
        sa.Column("placement", sa.String(64), nullable=False, server_default="homepage"),
        sa.Column("status", sa.String(24), nullable=False, server_default="Draft"),
        sa.Column("starts_at", sa.DateTime(), nullable=True),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_sales_banners_status", "sales_banners", ["status"])
        op.create_index("ix_sales_banners_created_by_id", "sales_banners", ["created_by_id"])
    if "developer_issues" not in existing:
        op.create_table(
        "developer_issues",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("issue_code", sa.String(32), nullable=False, unique=True),
        sa.Column("reporter_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("page_url", sa.String(1024), nullable=True),
        sa.Column("trace_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_developer_issues_issue_code", "developer_issues", ["issue_code"])
        op.create_index("ix_developer_issues_reporter_id", "developer_issues", ["reporter_id"])
        op.create_index("ix_developer_issues_severity", "developer_issues", ["severity"])
        op.create_index("ix_developer_issues_status", "developer_issues", ["status"])
        op.create_index("ix_developer_issues_trace_id", "developer_issues", ["trace_id"])
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        bind.execute(sa.text("INSERT OR IGNORE INTO roles (name, description, created_at, updated_at, is_deleted) VALUES ('developer', 'Technical operations and troubleshooting role', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 0)"))
    else:
        bind.execute(sa.text("INSERT INTO roles (name, description, created_at, updated_at, is_deleted) VALUES ('developer', 'Technical operations and troubleshooting role', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, false) ON CONFLICT (name) DO NOTHING"))


def downgrade() -> None:
    op.drop_table("developer_issues")
    op.drop_table("sales_banners")
    op.execute("DELETE FROM roles WHERE name = 'developer'")
