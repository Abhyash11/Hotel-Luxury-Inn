from app.extensions import db
from app.models.staff_permission import StaffPermission
from app.models.user import ROLE_ADMIN, ROLE_KITCHEN, ROLE_RECEPTION, ROLE_HOUSEKEEPING
from app.services.permissions import allowed


def test_housekeeping_permissions(app, make_user):
    cleaner = make_user(email="cleaner@example.com", role=ROLE_HOUSEKEEPING)
    assert allowed(cleaner, "housekeeping")
    assert not allowed(cleaner, "hotel_photos")
    assert not allowed(cleaner, "restaurant_view")


def test_permission_revocation(app, make_user):
    receptionist = make_user(email="reception14@example.com", role=ROLE_RECEPTION)
    assert allowed(receptionist, "hotel_photos")
    db.session.add(StaffPermission(user_id=receptionist.id, permission="hotel_photos", allowed=False))
    db.session.commit()
    assert not allowed(receptionist, "hotel_photos")


def test_ineligible_permission_cannot_be_granted(app, make_user):
    kitchen = make_user(email="kitchen14@example.com", role=ROLE_KITCHEN)
    db.session.add(StaffPermission(user_id=kitchen.id, permission="hotel_photos", allowed=True))
    db.session.commit()
    assert not allowed(kitchen, "hotel_photos")


def test_admin_access(app, make_user):
    admin = make_user(email="admin14@example.com", role=ROLE_ADMIN)
    assert allowed(admin, "hotel_photos")
    assert allowed(admin, "housekeeping")
