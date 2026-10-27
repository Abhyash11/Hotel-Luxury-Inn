from datetime import date, timedelta

from sqlalchemy import select

from app.extensions import db
from app.models.hotel import Reservation, Room, RoomType
from app.models.user import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_RECEPTION
from app.services.hotel import create_reservation

PASSWORD = "CorrectHorse123"


def login_as(app, make_user, role):
    email = role + "@frontdesk.test"
    make_user(email=email, role=role)
    client = app.test_client()
    response = client.post(
        "/auth/login",
        data={"email": email, "password": PASSWORD},
    )
    assert response.status_code == 302
    return client


def make_booking(start=None, status="confirmed"):
    if start is None:
        start = date.today()
    room_type = RoomType(
        name="Front Desk Deluxe",
        base_rate_cents=150000,
        max_adults=2,
        max_guests=3,
    )
    db.session.add(room_type)
    db.session.flush()
    room = Room(
        room_number="D501",
        room_type_id=room_type.id,
        housekeeping_status="clean",
    )
    db.session.add(room)
    db.session.commit()

    reservation = create_reservation(
        room_type=room_type,
        check_in=start,
        check_out=start + timedelta(days=2),
        adults=2,
        guest_name="Front Desk Guest",
        guest_email="guest@example.com",
        status=status,
    )
    return reservation, room


def action(client, reservation, name):
    return client.post(
        f"/admin/hotel/reservations/{reservation.id}/{name}"
    )


def test_anonymous_cannot_open_front_desk(client):
    response = client.get("/admin/hotel/reservations")
    assert response.status_code == 302


def test_customer_cannot_access_staff_pages(app, make_user):
    client = login_as(app, make_user, ROLE_CUSTOMER)
    assert client.get("/admin/hotel/reservations").status_code == 403
    assert client.get("/admin/hotel/housekeeping").status_code == 403


def test_receptionist_can_open_staff_pages(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    assert client.get("/admin/hotel/reservations").status_code == 200
    assert client.get("/admin/hotel/housekeeping").status_code == 200


def test_receptionist_cannot_edit_room_setup(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    assert client.get("/admin/hotel/rooms").status_code == 403


def test_confirm_pending_booking(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking(status="pending")
    response = action(client, reservation, "confirm")
    assert response.status_code == 302
    db.session.refresh(reservation)
    assert reservation.status == "confirmed"


def test_check_in_guest(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking()
    response = action(client, reservation, "check-in")
    assert response.status_code == 302
    db.session.refresh(reservation)
    assert reservation.status == "checked_in"


def test_dirty_room_blocks_check_in(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking()
    room.housekeeping_status = "dirty"
    db.session.commit()
    action(client, reservation, "check-in")
    db.session.refresh(reservation)
    assert reservation.status == "confirmed"


def test_early_check_in_is_rejected(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking(
        start=date.today() + timedelta(days=3)
    )
    action(client, reservation, "check-in")
    db.session.refresh(reservation)
    assert reservation.status == "confirmed"


def test_check_out_marks_room_dirty(app, make_user):
    from app.services.guest_account import record_guest_payment

    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking(status="confirmed")

    response = action(client, reservation, "check-in")
    assert response.status_code == 302
    db.session.refresh(reservation)
    assert reservation.status == "checked_in"

    receptionist = make_user(
        email="checkout-payment@frontdesk.test",
        role=ROLE_RECEPTION,
    )

    record_guest_payment(
        reservation,
        amount_cents=reservation.total_cents,
        method="cash",
        received_by_id=receptionist.id,
    )

    response = action(client, reservation, "check-out")
    assert response.status_code == 302

    db.session.refresh(reservation)
    db.session.refresh(room)

    assert reservation.status == "checked_out"
    assert room.housekeeping_status == "dirty"


def test_unpaid_guest_cannot_check_out(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking(status="confirmed")

    action(client, reservation, "check-in")
    db.session.refresh(reservation)
    assert reservation.status == "checked_in"

    response = action(client, reservation, "check-out")
    assert response.status_code == 302

    db.session.refresh(reservation)
    db.session.refresh(room)

    assert reservation.status == "checked_in"
    assert room.housekeeping_status == "clean"



def test_housekeeping_update(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking()
    response = client.post(
        f"/admin/hotel/housekeeping/{room.id}",
        data={"status": "inspected"},
    )
    assert response.status_code == 302
    db.session.refresh(room)
    assert room.housekeeping_status == "inspected"


def test_invalid_housekeeping_status_rejected(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    reservation, room = make_booking()
    client.post(
        f"/admin/hotel/housekeeping/{room.id}",
        data={"status": "unknown"},
    )
    db.session.refresh(room)
    assert room.housekeeping_status == "clean"


def test_invalid_reservation_transition_rejected(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking(status="pending")
    action(client, reservation, "check-out")
    db.session.refresh(reservation)
    assert reservation.status == "pending"


def test_expired_hold_cannot_be_confirmed(app, make_user):
    from datetime import datetime, timedelta, timezone

    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking(status="pending")
    reservation.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
    db.session.commit()

    response = action(client, reservation, "confirm")
    assert response.status_code == 302

    db.session.refresh(reservation)
    assert reservation.status == "pending"


def test_valid_hold_can_be_confirmed(app, make_user):
    from datetime import datetime, timedelta, timezone

    client = login_as(app, make_user, ROLE_RECEPTION)
    reservation, room = make_booking(status="pending")
    reservation.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=10)
    db.session.commit()

    response = action(client, reservation, "confirm")
    assert response.status_code == 302

    db.session.refresh(reservation)
    assert reservation.status == "confirmed"
    assert reservation.expires_at is None
