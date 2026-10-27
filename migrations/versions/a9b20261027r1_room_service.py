"""Add room-service restaurant orders and guest room charges.

Revision ID: a9b20261027r1
Revises: 7fb9f3365359
"""
from alembic import op
import sqlalchemy as sa

revision = "a9b20261027r1"
down_revision = "7fb9f3365359"
branch_labels = None
depends_on = None

def _batch_recreate_mode():
    """Rebuild on SQLite; alter tables directly on PostgreSQL."""
    return "always" if op.get_bind().dialect.name == "sqlite" else "never"

def upgrade():
    with op.batch_alter_table("restaurant_orders", recreate=_batch_recreate_mode()) as batch:
        batch.drop_constraint("ck_restaurant_orders_type", type_="check")
        batch.drop_constraint("ck_restaurant_orders_table", type_="check")
        batch.add_column(sa.Column("reservation_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_restaurant_orders_reservation", "reservations", ["reservation_id"], ["id"])
        batch.create_check_constraint("ck_restaurant_orders_type", "order_type IN ('dine_in', 'takeaway', 'room_service')")
        batch.create_check_constraint("ck_restaurant_orders_table", "(order_type = 'dine_in' AND table_id IS NOT NULL) OR (order_type IN ('takeaway', 'room_service') AND table_id IS NULL)")
        batch.create_index("ix_restaurant_orders_reservation_id", ["reservation_id"])
    op.create_table("restaurant_room_charges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("restaurant_orders.id"), nullable=False, unique=True),
        sa.Column("reservation_id", sa.Integer(), sa.ForeignKey("reservations.id"), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("posted_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_cents >= 0", name="ck_room_charge_amount"),
    )
    op.create_index("ix_restaurant_room_charges_reservation_id", "restaurant_room_charges", ["reservation_id"])

def downgrade():
    op.drop_index("ix_restaurant_room_charges_reservation_id", table_name="restaurant_room_charges")
    op.drop_table("restaurant_room_charges")
    with op.batch_alter_table("restaurant_orders", recreate=_batch_recreate_mode()) as batch:
        batch.drop_constraint("ck_restaurant_orders_type", type_="check")
        batch.drop_constraint("ck_restaurant_orders_table", type_="check")
        batch.drop_index("ix_restaurant_orders_reservation_id")
        batch.drop_constraint("fk_restaurant_orders_reservation", type_="foreignkey")
        batch.drop_column("reservation_id")
        batch.create_check_constraint("ck_restaurant_orders_type", "order_type IN ('dine_in', 'takeaway')")
        batch.create_check_constraint("ck_restaurant_orders_table", "(order_type = 'dine_in' AND table_id IS NOT NULL) OR (order_type = 'takeaway' AND table_id IS NULL)")
