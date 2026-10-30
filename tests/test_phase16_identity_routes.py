"""Phase 16.5 staff guest identity route security tests."""

from datetime import date, datetime, timezone

import pytest

from app.extensions import db
from app.models.audit import AuditLog
from app.models.guest_identity import GuestIdentity
from app.models.hotel import Room, RoomType
from app.models.staff_permission import StaffPermission
from app.models.user import ROLE_ADMIN, ROLE_RECEPTION, ROLE_HOUSEKEEPING
from app.services.hotel import create_reservation


@pytest.fixture()
def identity(app):
    room_type = RoomType(
        name="Route Test Room",
        base_rate_cents=10000,
        max_adults=2,
        max_guests=3,
    )
    db.session.add(room_type)
    db.session.flush()

    db.session.add(
        Room(room_number="917", room_type_id=room_type.id)
    )
    db.session.commit()

    reservation = create_reservation(
        room_type=room_type,
        check_in=date(2030, 1, 10),
        check_out=date(2030, 1, 12),
        adults=2,
        children=0,
        guest_name="Route Test Guest",
        guest_email="routeguest@example.com",
        today=date(2030, 1, 1),
        now=datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc),
    )

    guest = GuestIdentity(
        reservation_id=reservation.id,
        full_name="Route Test Guest",
        document_type="passport",
        status="submitted",
    )
    db.session.add(guest)
    db.session.commit()

    return guest


def login(client, user):
    response = client.post(
        "/auth/login",
        data={
            "email": user.email,
            "password": "CorrectHorse123",
        },
    )
    assert response.status_code == 302


def view_url(identity):
    return (
        f"/admin/hotel/reservations/"
        f"{identity.reservation_id}/identities"
    )


def action_url(identity, decision="verified", reservation_id=None):
    if reservation_id is None:
        reservation_id = identity.reservation_id

    return (
        f"/admin/hotel/reservations/{reservation_id}"
        f"/identities/{identity.id}/{decision}"
    )


def test_anonymous_cannot_view_identity(client, identity):
    response = client.get(view_url(identity))
    assert response.status_code in (302, 401, 403)


def test_anonymous_cannot_verify_identity(client, identity):
    response = client.post(action_url(identity))
    assert response.status_code in (302, 401, 403)
    assert identity.status == "submitted"


def test_admin_can_view_identity(client, identity, make_user):
    admin = make_user(
        email="route-admin-view@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    response = client.get(view_url(identity))

    assert response.status_code == 200
    assert b"Route Test Guest" in response.data


def test_receptionist_denied_view_by_default(client, identity, make_user):
    receptionist = make_user(
        email="route-reception-view@example.com",
        role=ROLE_RECEPTION,
    )
    login(client, receptionist)

    assert client.get(view_url(identity)).status_code == 403


def test_receptionist_can_view_when_granted(client, identity, make_user):
    receptionist = make_user(
        email="route-reception-granted@example.com",
        role=ROLE_RECEPTION,
    )

    db.session.add(
        StaffPermission(
            user_id=receptionist.id,
            permission="guest_identity_view",
            allowed=True,
        )
    )
    db.session.commit()

    login(client, receptionist)

    assert client.get(view_url(identity)).status_code == 200


def test_housekeeping_cannot_view_identity(client, identity, make_user):
    cleaner = make_user(
        email="route-cleaner@example.com",
        role=ROLE_HOUSEKEEPING,
    )
    login(client, cleaner)

    assert client.get(view_url(identity)).status_code == 403


def test_admin_can_verify_identity(client, identity, make_user):
    admin = make_user(
        email="route-admin-verify@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    response = client.post(action_url(identity))

    assert response.status_code == 302
    assert identity.status == "verified"

    audit = AuditLog.query.filter_by(
        action="guest_identity_verified"
    ).first()
    assert audit is not None
    assert audit.user_id == admin.id


def test_admin_can_reject_identity(client, identity, make_user):
    admin = make_user(
        email="route-admin-reject@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    response = client.post(action_url(identity, "rejected"))

    assert response.status_code == 302
    assert identity.status == "rejected"


def test_receptionist_cannot_verify_by_default(client, identity, make_user):
    receptionist = make_user(
        email="route-reception-denied@example.com",
        role=ROLE_RECEPTION,
    )
    login(client, receptionist)

    assert client.post(action_url(identity)).status_code == 403
    assert identity.status == "submitted"


def test_receptionist_can_verify_when_granted(client, identity, make_user):
    receptionist = make_user(
        email="route-reception-verify@example.com",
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

    login(client, receptionist)

    response = client.post(action_url(identity))

    assert response.status_code == 302
    assert identity.status == "verified"


def test_invalid_decision_returns_404(client, identity, make_user):
    admin = make_user(
        email="route-invalid@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    assert client.post(
        action_url(identity, "unknown")
    ).status_code == 404

    assert identity.status == "submitted"


def test_reservation_mismatch_returns_404(client, identity, make_user):
    admin = make_user(
        email="route-mismatch@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    assert client.post(
        action_url(
            identity,
            reservation_id=identity.reservation_id + 9999,
        )
    ).status_code == 404

    assert identity.status == "submitted"


def test_verified_identity_cannot_be_verified_again(client, identity, make_user):
    admin = make_user(
        email="route-repeat@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    assert client.post(action_url(identity)).status_code == 302
    assert client.post(action_url(identity)).status_code == 302

    assert identity.status == "verified"
    assert AuditLog.query.filter_by(
        action="guest_identity_verified"
    ).count() == 1


def test_verify_without_csrf_token_is_rejected(
    app, client, identity, make_user
):
    admin = make_user(
        email="route-csrf-admin@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    app.config["WTF_CSRF_ENABLED"] = True

    response = client.post(action_url(identity))

    assert response.status_code == 400
    db.session.refresh(identity)
    assert identity.status == "submitted"


def test_reject_without_csrf_token_is_rejected(
    app, client, identity, make_user
):
    admin = make_user(
        email="route-csrf-reject@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    app.config["WTF_CSRF_ENABLED"] = True

    response = client.post(action_url(identity, "rejected"))

    assert response.status_code == 400
    db.session.refresh(identity)
    assert identity.status == "submitted"


def test_admin_sees_verification_buttons(client, identity, make_user):
    admin = make_user(
        email="buttons-admin@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    response = client.get(view_url(identity))

    assert response.status_code == 200
    assert b"Verify" in response.data
    assert b"Reject" in response.data


def test_view_only_receptionist_cannot_see_buttons(
    client, identity, make_user
):
    receptionist = make_user(
        email="buttons-reception@example.com",
        role=ROLE_RECEPTION,
    )

    db.session.add(
        StaffPermission(
            user_id=receptionist.id,
            permission="guest_identity_view",
            allowed=True,
        )
    )
    db.session.commit()

    login(client, receptionist)

    response = client.get(view_url(identity))

    assert response.status_code == 200
    assert b"Verify" not in response.data
    assert b"Reject" not in response.data


def test_valid_csrf_token_allows_verification(
    app, client, identity, make_user
):
    import re

    admin = make_user(
        email="valid-csrf-admin@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    app.config["WTF_CSRF_ENABLED"] = True

    page = client.get(view_url(identity))
    assert page.status_code == 200

    match = re.search(
        rb'name="csrf_token" value="([^"]+)"',
        page.data,
    )
    assert match is not None

    token = match.group(1).decode()

    response = client.post(
        action_url(identity),
        data={"csrf_token": token},
    )

    assert response.status_code == 302
    db.session.refresh(identity)
    assert identity.status == "verified"





def test_reservation_identity_link_respects_view_permission(
    client, identity, make_user
):
    admin = make_user(
        email="identity-link-admin@example.com",
        role=ROLE_ADMIN,
    )
    login(client, admin)

    response = client.get("/admin/hotel/reservations")
    assert response.status_code == 200
    assert view_url(identity).encode() in response.data

    logout_response = client.post("/auth/logout")
    assert logout_response.status_code == 302

    receptionist = make_user(
        email="identity-link-reception@example.com",
        role=ROLE_RECEPTION,
    )
    login(client, receptionist)

    response = client.get("/admin/hotel/reservations")
    assert response.status_code == 200
    assert view_url(identity).encode() not in response.data
