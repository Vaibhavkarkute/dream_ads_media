"""Track enquiry source and staff attribution.

Revision ID: 009_enquiry_staff_attribution
Revises: 008_campaign_checkout_review
"""
from alembic import op
import sqlalchemy as sa

revision = "009_enquiry_staff_attribution"
down_revision = "008_campaign_checkout_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "enquiries" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("enquiries")}
    with op.batch_alter_table("enquiries") as batch:
        if "source" not in columns:
            batch.add_column(sa.Column("source", sa.String(32), nullable=False, server_default="public"))
        if "created_by_user_id" not in columns:
            batch.add_column(sa.Column("created_by_user_id", sa.Integer(), nullable=True))
            batch.create_foreign_key("fk_enquiries_created_by_user", "users", ["created_by_user_id"], ["id"])
        if "created_by_role" not in columns:
            batch.add_column(sa.Column("created_by_role", sa.String(64), nullable=True))
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("enquiries")}
    if "ix_enquiries_source" not in indexes:
        op.create_index("ix_enquiries_source", "enquiries", ["source"])
    if "ix_enquiries_created_by_user_id" not in indexes:
        op.create_index("ix_enquiries_created_by_user_id", "enquiries", ["created_by_user_id"])


def downgrade() -> None:
    op.drop_index("ix_enquiries_created_by_user_id", table_name="enquiries")
    op.drop_index("ix_enquiries_source", table_name="enquiries")
    with op.batch_alter_table("enquiries") as batch:
        batch.drop_constraint("fk_enquiries_created_by_user", type_="foreignkey")
        batch.drop_column("created_by_role")
        batch.drop_column("created_by_user_id")
        batch.drop_column("source")
