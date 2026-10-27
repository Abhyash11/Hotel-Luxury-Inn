"""Small, explicit permission catalogue; admin always has full access."""
from ..extensions import db
from ..models.staff_permission import StaffPermission

PERMISSIONS = {
    "housekeeping": "View and update room cleaning status",
    "hotel_photos": "Manage hotel photographs",
    "restaurant_view": "View restaurant orders",
    "restaurant_create": "Create restaurant orders",
}
DEFAULTS = {
    "housekeeping": {"manager", "receptionist", "housekeeping"},
    "hotel_photos": {"manager", "receptionist"},
    "restaurant_view": {"manager", "restaurant_staff", "kitchen_staff"},
    "restaurant_create": {"manager", "restaurant_staff"},
}
ELIGIBLE = {
    "housekeeping": {"manager", "receptionist", "housekeeping"},
    "hotel_photos": {"manager", "receptionist"},
    "restaurant_view": {"manager", "restaurant_staff", "kitchen_staff"},
    "restaurant_create": {"manager", "restaurant_staff"},
}

def allowed(user, permission):
    if not user.is_authenticated or not user.active:
        return False
    if user.role == "admin":
        return True
    if permission not in PERMISSIONS or user.role not in ELIGIBLE[permission]:
        return False
    override = db.session.get(StaffPermission, (user.id, permission))
    return override.allowed if override is not None else user.role in DEFAULTS[permission]
