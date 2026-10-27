"""Guest account payments for advance, partial and checkout collection.

Revision ID: c11b20261027
Revises: a9b20261027r1
"""
from alembic import op
import sqlalchemy as sa

revision = "c11b20261027"
down_revision = "a9b20261027r1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("guest_payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reservation_id", sa.Integer(), sa.ForeignKey("reservations.id"), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("reference", sa.String(100)),
        sa.Column("received_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_cents > 0", name="ck_guest_payments_positive"),
        sa.CheckConstraint("method IN ('cash', 'bank_transfer', 'card', 'other')", name="ck_guest_payments_method"),
    )
    op.create_index("ix_guest_payments_reservation_id", "guest_payments", ["reservation_id"])


def downgrade():
    op.drop_index("ix_guest_payments_reservation_id", table_name="guest_payments")
    op.drop_table("guest_payments")
