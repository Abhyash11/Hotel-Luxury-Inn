from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db, login_manager
from .base import TimestampMixin

ROLE_ADMIN = "admin"
ROLE_MANAGER = "manager"
ROLE_RECEPTION = "receptionist"
ROLE_RESTAURANT = "restaurant_staff"
ROLE_KITCHEN = "kitchen_staff"
ROLE_HOUSEKEEPING = "housekeeping"
ROLE_CUSTOMER = "customer"

STAFF_ROLES = (
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_RECEPTION,
    ROLE_RESTAURANT,
    ROLE_KITCHEN,
    ROLE_HOUSEKEEPING,
)
ALL_ROLES = STAFF_ROLES + (ROLE_CUSTOMER,)


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30))
    role = db.Column(db.String(30), nullable=False, default=ROLE_CUSTOMER)
    active = db.Column(db.Boolean, nullable=False, default=True)

    __table_args__ = (
        db.CheckConstraint(
            "role IN (" + ", ".join("'" + r + "'" for r in ALL_ROLES) + ")",
            name="ck_users_role",
        ),
    )

    @property
    def is_active(self):
        return self.active

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_staff(self):
        return self.role in STAFF_ROLES


@login_manager.user_loader
def load_user(user_id):
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return None
    user = db.session.get(User, uid)
    if user is None or not user.active:
        return None
    return user
