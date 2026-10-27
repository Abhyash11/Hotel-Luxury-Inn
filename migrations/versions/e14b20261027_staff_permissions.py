"""Housekeeping role and individual staff permissions.

Revision ID: e14b20261027
Revises: d13b20261027
"""
from alembic import op
import sqlalchemy as sa

revision = "e14b20261027"
down_revision = "d13b20261027"
branch_labels = None
depends_on = None

def _batch_recreate_mode():
    """Rebuild on SQLite; alter tables directly on PostgreSQL."""
    return "always" if op.get_bind().dialect.name == "sqlite" else "never"


def upgrade():
    # SQLite requires rebuilding the table to replace the existing role constraint.
    with op.batch_alter_table('users', recreate=_batch_recreate_mode()) as batch:
        batch.drop_constraint('ck_users_role', type_='check')
        batch.create_check_constraint('ck_users_role', "role IN ('admin', 'manager', 'receptionist', 'restaurant_staff', 'kitchen_staff', 'housekeeping', 'customer')")
    op.create_table('staff_permissions',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('permission', sa.String(64), primary_key=True),
        sa.Column('allowed', sa.Boolean(), nullable=False))


def downgrade():
    op.drop_table('staff_permissions')
    with op.batch_alter_table('users', recreate=_batch_recreate_mode()) as batch:
        batch.drop_constraint('ck_users_role', type_='check')
        batch.create_check_constraint('ck_users_role', "role IN ('admin', 'manager', 'receptionist', 'restaurant_staff', 'kitchen_staff', 'customer')")
