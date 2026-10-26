import re
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.hotel import RatePeriod, Reservation, Room, RoomNight, RoomType
from app.services.hotel import (
    MAX_NIGHTS,
    BookingError,
    available_room_types,
    block_room,
    cancel_reservation,
    change_status,
    create_reservation,
)

TODAY = date(2030, 1, 1)
NOW = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


def d(day):
    return date(2030, 1, day)


def book(room_type, check_in, check_out, **overrides):
    args = dict(
        room_type=room_type,
        check_in=check_in,
        check_out=check_out,
        adults=2,
        children=0,
        guest_name="Test Guest",
        guest_email="guest@hotelguest.com",
        today=TODAY,
        now=NOW,
    )
    args.update(overrides)
    return create_reservation(**args)


@pytest.fixture()
def deluxe(app):
    room_type = RoomType(
        name="Deluxe", base_rate_cents=10000, max_adults=2, max_guests=3
    )
    db.session.add(room_type)
    db.session.flush()
    db.session.add_all(
        [
            Room(room_number="101", room_type_id=room_type.id),
            Room(room_number="102", room_type_id=room_type.id),
        ]
    )
    db.session.commit()
    return room_type


def test_price_uses_base_rate_per_night(deluxe):
    reservation = book(deluxe, d(10), d(13))
    assert reservation.total_cents == 30000


def test_seasonal_rate_applies_only_to_its_nights(deluxe):
    db.session.add(
        RatePeriod(
            room_type_id=deluxe.id,
            name="Festival",
            start_date=d(3),
            end_date=d(5),
            nightly_rate_cents=15000,
        )
    )
    db.session.commit()
    # nights: 2 (base), 3 and 4 (festival), 5 (base - period end is excluded)
    reservation = book(deluxe, d(2), d(6))
    assert reservation.total_cents == 50000


def test_later_rate_period_wins_when_periods_overlap(deluxe):
    db.session.add_all(
        [
            RatePeriod(
                room_type_id=deluxe.id,
                name="Season",
                start_date=d(10),
                end_date=d(20),
                nightly_rate_cents=12000,
            ),
            RatePeriod(
                room_type_id=deluxe.id,
                name="Holiday",
                start_date=d(12),
                end_date=d(14),
                nightly_rate_cents=20000,
            ),
        ]
    )
    db.session.commit()
    reservation = book(deluxe, d(11), d(15))
    assert reservation.total_cents == 64000


def test_search_lists_room_types_with_free_rooms(deluxe):
    results = available_room_types(d(10), d(12), 2, 0, today=TODAY)
    assert len(results) == 1
    assert results[0]["room_type"].id == deluxe.id
    assert results[0]["rooms_left"] == 2
    assert results[0]["total_cents"] == 20000
    book(deluxe, d(10), d(12))
    book(deluxe, d(10), d(12))
    assert available_room_types(d(10), d(12), 2, 0, today=TODAY) == []


@pytest.mark.parametrize(
    "check_in,check_out",
    [
        (date(2029, 12, 31), d(3)),
        (d(5), d(5)),
        (d(6), d(5)),
        (d(1), d(1) + timedelta(days=MAX_NIGHTS + 1)),
    ],
)
def test_invalid_dates_are_rejected(deluxe, check_in, check_out):
    with pytest.raises(BookingError):
        book(deluxe, check_in, check_out)


@pytest.mark.parametrize("adults,children", [(0, 0), (3, 0), (2, 2), (2, -1)])
def test_party_must_fit_the_room(deluxe, adults, children):
    with pytest.raises(BookingError):
        book(deluxe, d(10), d(12), adults=adults, children=children)


def test_two_rooms_take_two_bookings_then_it_is_full(deluxe):
    first = book(deluxe, d(10), d(12))
    second = book(deluxe, d(10), d(12))
    assert first.room_id != second.room_id
    with pytest.raises(BookingError):
        book(deluxe, d(10), d(12))


def test_back_to_back_stays_are_allowed(deluxe):
    book(deluxe, d(10), d(12))
    book(deluxe, d(10), d(12))
    third = book(deluxe, d(12), d(14))  # check-in on the other guests' check-out day
    assert third.status == "pending"


def test_partial_overlap_is_blocked(deluxe):
    book(deluxe, d(10), d(12))
    book(deluxe, d(10), d(12))
    with pytest.raises(BookingError):
        book(deluxe, d(11), d(13))


def test_cancelled_reservation_frees_the_room(deluxe):
    first = book(deluxe, d(10), d(12), status="confirmed")
    book(deluxe, d(10), d(12), status="confirmed")
    cancel_reservation(first, "Guest changed plans", now=NOW)
    third = book(deluxe, d(10), d(12))
    assert third.room_id == first.room_id


def test_expired_hold_frees_the_room(deluxe):
    first = book(deluxe, d(10), d(12))
    book(deluxe, d(10), d(12))
    assert first.status == "pending"
    assert first.expires_at is not None
    third = book(deluxe, d(10), d(12), now=NOW + timedelta(minutes=31))
    assert third.status == "pending"
    db.session.refresh(first)
    assert first.status == "cancelled"


def test_confirmed_booking_never_expires(deluxe):
    first = book(deluxe, d(10), d(12), status="confirmed")
    book(deluxe, d(10), d(12), status="confirmed")
    assert first.expires_at is None
    with pytest.raises(BookingError):
        book(deluxe, d(10), d(12), now=NOW + timedelta(days=5))


def test_maintenance_block_keeps_room_unbookable(deluxe):
    room_101 = db.session.scalar(select(Room).where(Room.room_number == "101"))
    block_room(room_101, d(10), d(15), "Broken air conditioning")
    reservation = book(deluxe, d(10), d(12))
    assert db.session.get(Room, reservation.room_id).room_number == "102"
    with pytest.raises(BookingError):
        book(deluxe, d(10), d(12))


def test_cannot_block_a_room_that_is_booked(deluxe):
    reservation = book(deluxe, d(10), d(12))
    room = db.session.get(Room, reservation.room_id)
    with pytest.raises(BookingError):
        block_room(room, d(11), d(13), "Repainting")


def test_database_itself_refuses_a_double_booked_night(deluxe):
    first = book(deluxe, d(10), d(12))
    second = book(deluxe, d(10), d(12))
    db.session.add(
        RoomNight(
            room_id=first.room_id,
            night=d(10),
            reservation_id=second.id,
            rate_cents=1,
        )
    )
    with pytest.raises(IntegrityError):
        db.session.flush()
    db.session.rollback()


def test_status_transitions_are_enforced(deluxe):
    reservation = book(deluxe, d(10), d(12))
    change_status(reservation, "confirmed")
    with pytest.raises(BookingError):
        change_status(reservation, "pending")
    change_status(reservation, "checked_in")
    change_status(reservation, "checked_out")
    with pytest.raises(BookingError):
        change_status(reservation, "confirmed")


def test_confirming_clears_expiry_and_keeps_the_room_held(deluxe):
    reservation = book(deluxe, d(10), d(12))
    assert reservation.expires_at is not None
    change_status(reservation, "confirmed")
    assert reservation.expires_at is None
    count = db.session.scalar(
        select(func.count())
        .select_from(RoomNight)
        .where(RoomNight.reservation_id == reservation.id)
    )
    assert count == 2


def test_references_are_unique_and_hard_to_guess(deluxe):
    first = book(deluxe, d(10), d(12))
    second = book(deluxe, d(10), d(12))
    assert first.reference != second.reference
    assert re.fullmatch(r"RSV-[A-HJ-NP-Z2-9]{8}", first.reference)


def test_price_is_a_snapshot_when_rates_change_later(deluxe):
    reservation = book(deluxe, d(10), d(12))
    deluxe.base_rate_cents = 99999
    db.session.commit()
    assert db.session.get(Reservation, reservation.id).total_cents == 20000
