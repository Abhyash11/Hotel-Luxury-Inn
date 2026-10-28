from app.extensions import db
from app.models.staff_permission import StaffPermission
from app.models.user import (
    ROLE_ADMIN,
    ROLE_RECEPTION,
    ROLE_HOUSEKEEPING,
    ROLE_KITCHEN,
)
from app.services.permissions import allowed


IDENTITY_PERMISSIONS = (
    "guest_identity_view",
    "guest_identity_verify",
    "guest_identity_manage",
)


def test_admin_has_identity_permissions(app, make_user):
    admin = make_user(
        email="admin16@example.com",
        role=ROLE_ADMIN,
    )

    for permission in IDENTITY_PERMISSIONS:
        assert allowed(admin, permission)


def test_inactive_admin_is_denied(app, make_user):
    admin = make_user(
        email="inactiveadmin16@example.com",
        role=ROLE_ADMIN,
        active=False,
    )

    for permission in IDENTITY_PERMISSIONS:
        assert not allowed(admin, permission)


def test_receptionist_denied_by_default(app, make_user):
    receptionist = make_user(
        email="reception16@example.com",
        role=ROLE_RECEPTION,
    )

    for permission in IDENTITY_PERMISSIONS:
        assert not allowed(receptionist, permission)


def test_receptionist_can_receive_explicit_verification_permission(app, make_user):
    receptionist = make_user(
        email="verify16@example.com",
        role=ROLE_RECEPTION,
    )

    db.session.add(
        StaffPermission(
            user_id=receptionist.id,
            permission="guest_identity_verify",
            allowed=True,
        )
    )
    db.session.commit()

    assert allowed(receptionist, "guest_identity_verify")
    assert not allowed(receptionist, "guest_identity_view")
    assert not allowed(receptionist, "guest_identity_manage")


def test_explicit_permission_can_be_revoked(app, make_user):
    receptionist = make_user(
        email="revoke16@example.com",
        role=ROLE_RECEPTION,
    )

    permission = StaffPermission(
        user_id=receptionist.id,
        permission="guest_identity_view",
        allowed=True,
    )
    db.session.add(permission)
    db.session.commit()

    assert allowed(receptionist, "guest_identity_view")

    permission.allowed = False
    db.session.commit()

    assert not allowed(receptionist, "guest_identity_view")


def test_receptionist_cannot_manage_documents(app, make_user):
    receptionist = make_user(
        email="manage16@example.com",
        role=ROLE_RECEPTION,
    )

    db.session.add(
        StaffPermission(
            user_id=receptionist.id,
            permission="guest_identity_manage",
            allowed=True,
        )
    )
    db.session.commit()

    assert not allowed(receptionist, "guest_identity_manage")


def test_housekeeping_cannot_access_identity(app, make_user):
    cleaner = make_user(
        email="cleaner16@example.com",
        role=ROLE_HOUSEKEEPING,
    )

    for permission in IDENTITY_PERMISSIONS:
        db.session.add(
            StaffPermission(
                user_id=cleaner.id,
                permission=permission,
                allowed=True,
            )
        )

    db.session.commit()

    for permission in IDENTITY_PERMISSIONS:
        assert not allowed(cleaner, permission)


def test_kitchen_cannot_access_identity(app, make_user):
    kitchen = make_user(
        email="kitchen16@example.com",
        role=ROLE_KITCHEN,
    )

    for permission in IDENTITY_PERMISSIONS:
        assert not allowed(kitchen, permission)
