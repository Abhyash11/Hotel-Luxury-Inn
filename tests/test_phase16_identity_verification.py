"""Phase 16.4 guest identity verification service tests."""

import pytest

from app.extensions import db
from app.models.audit import AuditLog
from app.models.guest_identity import GuestIdentity
from app.models.staff_permission import StaffPermission
from app.models.user import (
    ROLE_ADMIN,
    ROLE_RECEPTION,
    ROLE_HOUSEKEEPING,
)
from app.services.guest_identity import (
    IdentityVerificationError,
    review_identity,
)


@pytest.fixture()
def identity(app):
    """Create a reservation and a submitted guest identity."""
    from datetime import date, datetime, timezone
    from app.models.hotel import RoomType, Room
    from app.services.hotel import create_reservation

    room_type = RoomType(
        name="Verification Test Room",
        base_rate_cents=10000,
        max_adults=2,
        max_guests=3,
    )
    db.session.add(room_type)
    db.session.flush()

    room = Room(
        room_number="916",
        room_type_id=room_type.id,
    )
    db.session.add(room)
    db.session.commit()

    reservation = create_reservation(
        room_type=room_type,
        check_in=date(2030, 1, 10),
        check_out=date(2030, 1, 12),
        adults=2,
        children=0,
        guest_name="Verification Guest",
        guest_email="verification@example.com",
        today=date(2030, 1, 1),
        now=datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc),
    )

    guest = GuestIdentity(
        reservation_id=reservation.id,
        full_name="Verification Guest",
        document_type="passport",
        status="submitted",
    )
    db.session.add(guest)
    db.session.commit()

    return guest


def test_admin_can_verify_submitted_identity(identity, make_user):
    admin = make_user(
        email="verify-admin@example.com",
        role=ROLE_ADMIN,
    )

    result = review_identity(identity, "verified", admin)

    assert result.status == "verified"

    audit = AuditLog.query.filter_by(
        action="guest_identity_verified"
    ).first()

    assert audit is not None
    assert audit.user_id == admin.id
    assert f"identity_id={identity.id}" in audit.detail


def test_admin_can_reject_submitted_identity(identity, make_user):
    admin = make_user(
        email="reject-admin@example.com",
        role=ROLE_ADMIN,
    )

    review_identity(identity, "rejected", admin)

    assert identity.status == "rejected"
    assert AuditLog.query.filter_by(
        action="guest_identity_rejected"
    ).count() == 1


def test_receptionist_denied_without_permission(identity, make_user):
    receptionist = make_user(
        email="denied-reception@example.com",
        role=ROLE_RECEPTION,
    )

    with pytest.raises(PermissionError):
        review_identity(identity, "verified", receptionist)

    assert identity.status == "submitted"


def test_authorized_receptionist_can_verify(identity, make_user):
    receptionist = make_user(
        email="allowed-reception@example.com",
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

    review_identity(identity, "verified", receptionist)

    assert identity.status == "verified"


def test_housekeeping_cannot_verify(identity, make_user):
    cleaner = make_user(
        email="identity-cleaner@example.com",
        role=ROLE_HOUSEKEEPING,
    )

    with pytest.raises(PermissionError):
        review_identity(identity, "verified", cleaner)

    assert identity.status == "submitted"


def test_cannot_verify_identity_not_submitted(identity, make_user):
    admin = make_user(
        email="not-submitted-admin@example.com",
        role=ROLE_ADMIN,
    )

    identity.status = "not_submitted"
    db.session.commit()

    with pytest.raises(IdentityVerificationError):
        review_identity(identity, "verified", admin)

    assert identity.status == "not_submitted"


def test_cannot_verify_identity_twice(identity, make_user):
    admin = make_user(
        email="twice-admin@example.com",
        role=ROLE_ADMIN,
    )

    review_identity(identity, "verified", admin)

    with pytest.raises(IdentityVerificationError):
        review_identity(identity, "verified", admin)

    assert AuditLog.query.filter_by(
        action="guest_identity_verified"
    ).count() == 1


def test_invalid_decision_is_rejected(identity, make_user):
    admin = make_user(
        email="invalid-decision-admin@example.com",
        role=ROLE_ADMIN,
    )

    with pytest.raises(IdentityVerificationError):
        review_identity(identity, "unknown", admin)

    assert identity.status == "submitted"


def test_commit_false_defers_database_commit(identity, make_user):
    admin = make_user(
        email="deferred-admin@example.com",
        role=ROLE_ADMIN,
    )

    review_identity(identity, "verified", admin, commit=False)

    assert identity.status == "verified"

    db.session.rollback()
    db.session.expire_all()

    saved = db.session.get(GuestIdentity, identity.id)

    assert saved.status == "submitted"
    assert AuditLog.query.filter_by(
        action="guest_identity_verified"
    ).count() == 0


def test_audit_does_not_expose_identity_details(identity, make_user):
    admin = make_user(
        email="privacy-admin@example.com",
        role=ROLE_ADMIN,
    )

    review_identity(identity, "verified", admin)

    audit = AuditLog.query.filter_by(
        action="guest_identity_verified"
    ).first()

    assert identity.full_name not in audit.detail
    assert identity.document_type not in audit.detail
