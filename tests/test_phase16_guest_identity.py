"""Phase 16 guest identity database tests."""

from datetime import date, datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.guest_identity import GuestIdentity
from app.models.hotel import Room, RoomType, Reservation
from app.services.hotel import create_reservation


@pytest.fixture()
def reservation(app):
    room_type = RoomType(
        name="Identity Test Deluxe",
        base_rate_cents=10000,
        max_adults=2,
        max_guests=3,
    )
    db.session.add(room_type)
    db.session.flush()

    room = Room(
        room_number="901",
        room_type_id=room_type.id,
    )
    db.session.add(room)
    db.session.commit()

    return create_reservation(
        room_type=room_type,
        check_in=date(2030, 1, 10),
        check_out=date(2030, 1, 12),
        adults=2,
        children=0,
        guest_name="Test Guest",
        guest_email="guest@hotelguest.com",
        today=date(2030, 1, 1),
        now=datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc),
    )


def test_multiple_guests_can_belong_to_one_reservation(reservation):
    first = GuestIdentity(
        reservation_id=reservation.id,
        full_name="First Guest",
        document_type="passport",
    )
    second = GuestIdentity(
        reservation_id=reservation.id,
        full_name="Second Guest",
        document_type="citizenship",
    )

    db.session.add_all([first, second])
    db.session.commit()

    guests = GuestIdentity.query.filter_by(
        reservation_id=reservation.id
    ).all()

    assert len(guests) == 2
    assert {guest.full_name for guest in guests} == {
        "First Guest",
        "Second Guest",
    }


def test_default_identity_status_is_not_submitted(reservation):
    guest = GuestIdentity(
        reservation_id=reservation.id,
        full_name="Test Guest",
    )
    db.session.add(guest)
    db.session.commit()

    assert guest.status == "not_submitted"


def test_invalid_identity_status_is_rejected(reservation):
    guest = GuestIdentity(
        reservation_id=reservation.id,
        full_name="Test Guest",
        status="invalid_status",
    )
    db.session.add(guest)

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_guest_identity_requires_existing_reservation(app):
    guest = GuestIdentity(
        reservation_id=999999,
        full_name="Unknown Guest",
    )
    db.session.add(guest)

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_deleting_reservation_removes_guest_identities(reservation):
    reservation_id = reservation.id

    guest = GuestIdentity(
        reservation_id=reservation_id,
        full_name="Test Guest",
    )
    db.session.add(guest)
    db.session.commit()

    guest_id = guest.id

    db.session.delete(reservation)
    db.session.commit()

    assert db.session.get(Reservation, reservation_id) is None
    assert db.session.get(GuestIdentity, guest_id) is None
