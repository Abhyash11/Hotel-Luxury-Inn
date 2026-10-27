"""Record actual guest check-in and checkout timestamps without backfilling.

Revision ID: d13b20261027
Revises: c11b20261027
"""
from alembic import op
import sqlalchemy as sa

revision = "d13b20261027"
down_revision = "c11b20261027"
branch_labels = None
depends_on = None

def upgrade():
    with op.batch_alter_table("reservations") as batch:
        batch.add_column(sa.Column("actual_check_in_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("actual_check_out_at", sa.DateTime(timezone=True), nullable=True))

def downgrade():
    with op.batch_alter_table("reservations") as batch:
        batch.drop_column("actual_check_out_at")
        batch.drop_column("actual_check_in_at")
