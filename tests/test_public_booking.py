from datetime import date, timedelta

import pytest

from app import create_app
from app.extensions import db
from app.models.hotel import Reservation, Room, RoomNight, RoomType


@pytest.fixture
def booking_app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        try:
            room_type = RoomType(
                name="Public Test Deluxe",
                base_rate_cents=500000,
                max_adults=2,
                max_guests=3,
                active=True,
            )
            db.session.add(room_type)
            db.session.flush()
            db.session.add(Room(
                room_number="P501",
                room_type_id=room_type.id,
                active=True,
                housekeeping_status="clean",
            ))
            db.session.commit()
            yield app, room_type.id
        finally:
            db.session.remove()
            db.drop_all()


def booking_details():
    return {
        "check_in": (date.today() + timedelta(days=7)).isoformat(),
        "check_out": (date.today() + timedelta(days=9)).isoformat(),
        "adults": "2",
        "children": "0",
        "guest_name": "Test Guest",
        "guest_email": "test@example.com",
    }


def test_room_search(booking_app):
    app, _ = booking_app
    client = app.test_client()
    details = booking_details()
    response = client.get("/rooms", query_string={
        key: details[key]
        for key in ("check_in", "check_out", "adults", "children")
    })
    assert response.status_code == 200
    assert b"Public Test Deluxe" in response.data
    assert b"10000.00" in response.data


def test_successful_booking_and_confirmation(booking_app):
    app, room_type_id = booking_app
    client = app.test_client()
    response = client.post(
        f"/rooms/{room_type_id}/book",
        data=booking_details(),
    )
    assert response.status_code == 302

    reservation = db.session.query(Reservation).one()
    assert reservation.status == "pending"
    assert reservation.total_cents == 1000000
    assert db.session.query(RoomNight).count() == 2

    confirmation = client.get("/booking/confirmation")
    assert confirmation.status_code == 200
    assert reservation.reference.encode() in confirmation.data


def test_double_booking_prevented(booking_app):
    app, room_type_id = booking_app
    client = app.test_client()
    url = f"/rooms/{room_type_id}/book"

    client.post(url, data=booking_details())
    client.post(url, data=booking_details())

    assert db.session.query(Reservation).count() == 1
    assert db.session.query(RoomNight).count() == 2


def test_invalid_dates_rejected(booking_app):
    app, room_type_id = booking_app
    client = app.test_client()
    details = booking_details()
    details["check_out"] = details["check_in"]

    response = client.post(
        f"/rooms/{room_type_id}/book",
        data=details,
    )
    assert response.status_code == 302
    assert db.session.query(Reservation).count() == 0


def test_confirmation_requires_session(booking_app):
    app, _ = booking_app
    response = app.test_client().get("/booking/confirmation")
    assert response.status_code == 302
