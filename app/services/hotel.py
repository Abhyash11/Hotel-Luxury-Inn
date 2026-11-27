from datetime import timezone
"""Hotel booking rules. Routes call these; they never repeat the rules."""
import secrets
from datetime import date, timedelta

from flask import current_app
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models.base import utcnow
from ..models.hotel import (
    RatePeriod,
    Reservation,
    Room,
    RoomBlock,
    RoomNight,
    RoomType,
)
from .audit import record

MAX_NIGHTS = 30
MAX_ATTEMPTS = 3

STATUS_TRANSITIONS = {
    "pending": {"confirmed", "cancelled"},
    "confirmed": {"checked_in", "cancelled", "no_show"},
    "checked_in": {"checked_out"},
    "checked_out": set(),
    "cancelled": set(),
    "no_show": set(),
}
# Statuses that give the room back (their stickers come off the calendar).
NON_BLOCKING = {"checked_out", "cancelled", "no_show"}

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class BookingError(Exception):
    """A problem we can show to the user in plain words."""


def new_reference():
    return "RSV-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))


def nights_between(check_in, check_out):
    return [check_in + timedelta(days=i) for i in range((check_out - check_in).days)]


def validate_dates(check_in, check_out, today=None):
    today = today or date.today()
    if check_in < today:
        raise BookingError("Check-in date cannot be in the past.")
    if check_out <= check_in:
        raise BookingError("Check-out must be after check-in.")
    if (check_out - check_in).days > MAX_NIGHTS:
        raise BookingError(
            "Stays are limited to " + str(MAX_NIGHTS) + " nights online."
        )


def validate_party(room_type, adults, children):
    if not room_type.active:
        raise BookingError("This room type is not available.")
    if adults < 1:
        raise BookingError("At least one adult is required.")
    if children < 0:
        raise BookingError("Number of children cannot be negative.")
    if adults > room_type.max_adults:
        raise BookingError(
            "This room allows at most " + str(room_type.max_adults) + " adults."
        )
    if adults + children > room_type.max_guests:
        raise BookingError(
            "This room allows at most " + str(room_type.max_guests) + " guests."
        )


def price_stay(room_type, check_in, check_out):
    """Return the price of each night, in cents. Later-created periods win."""
    periods = db.session.scalars(
        select(RatePeriod)
        .where(
            RatePeriod.room_type_id == room_type.id,
            RatePeriod.start_date < check_out,
            RatePeriod.end_date > check_in,
        )
        .order_by(RatePeriod.id)
    ).all()
    rates = []
    for night in nights_between(check_in, check_out):
        rate = room_type.base_rate_cents
        for period in periods:
            if period.start_date <= night < period.end_date:
                rate = period.nightly_rate_cents
        rates.append(rate)
    return rates


def release_expired_holds(now=None):
    """Give back rooms held by pending bookings whose time ran out."""
    now = now or utcnow()
    stale = db.session.scalars(
        select(Reservation).where(
            Reservation.status == "pending",
            Reservation.expires_at.is_not(None),
            Reservation.expires_at <= now,
        )
    ).all()
    for reservation in stale:
        reservation.status = "cancelled"
        reservation.cancelled_at = now
        reservation.cancel_reason = "Hold expired"
        db.session.execute(
            delete(RoomNight).where(RoomNight.reservation_id == reservation.id)
        )
    db.session.flush()
    return len(stale)


def available_rooms(room_type_id, check_in, check_out):
    """Rooms of this type with no sticker on any night of the stay."""
    busy = select(RoomNight.room_id).where(
        RoomNight.night >= check_in, RoomNight.night < check_out
    )
    return db.session.scalars(
        select(Room)
        .where(
            Room.room_type_id == room_type_id,
            Room.active.is_(True),
            Room.id.not_in(busy),
        )
        .order_by(Room.room_number)
    ).all()


def available_room_types(check_in, check_out, adults, children=0, today=None):
    """Search: room types that fit the party and have a free room."""
    validate_dates(check_in, check_out, today)
    release_expired_holds()
    db.session.commit()
    results = []
    room_types = db.session.scalars(
        select(RoomType).where(RoomType.active.is_(True)).order_by(RoomType.name)
    ).all()
    for room_type in room_types:
        try:
            validate_party(room_type, adults, children)
        except BookingError:
            continue
        rooms = available_rooms(room_type.id, check_in, check_out)
        if not rooms:
            continue
        rates = price_stay(room_type, check_in, check_out)
        results.append(
            {
                "room_type": room_type,
                "rooms_left": len(rooms),
                "nights": len(rates),
                "total_cents": sum(rates),
            }
        )
    return results


def create_reservation(
    *,
    room_type,
    check_in,
    check_out,
    adults,
    children=0,
    guest_name,
    guest_email,
    guest_phone=None,
    special_requests=None,
    user=None,
    status="pending",
    today=None,
    now=None,
):
    if status not in ("pending", "confirmed"):
        raise ValueError("New reservations start as pending or confirmed.")
    now = now or utcnow()
    validate_dates(check_in, check_out, today)
    validate_party(room_type, adults, children)

    room_type_id = room_type.id
    user_id = user.id if user is not None else None
    nights = nights_between(check_in, check_out)
    rates = price_stay(room_type, check_in, check_out)
    total = sum(rates)
    hold_minutes = current_app.config.get("PENDING_HOLD_MINUTES", 30)
    expires_at = now + timedelta(minutes=hold_minutes) if status == "pending" else None

    for _attempt in range(MAX_ATTEMPTS):
        release_expired_holds(now)
        rooms = available_rooms(room_type_id, check_in, check_out)
        if not rooms:
            db.session.commit()  # keep the expired-hold cleanup
            raise BookingError(
                "Sorry, no rooms of this type are available for those dates."
            )
        room_id = rooms[0].id
        try:
            reservation = Reservation(
                reference=new_reference(),
                user_id=user_id,
                room_type_id=room_type_id,
                room_id=room_id,
                check_in_date=check_in,
                check_out_date=check_out,
                adults=adults,
                children=children,
                guest_name=guest_name.strip(),
                guest_email=guest_email.strip().lower(),
                guest_phone=(guest_phone or "").strip() or None,
                special_requests=(special_requests or "").strip() or None,
                status=status,
                total_cents=total,
                expires_at=expires_at,
            )
            db.session.add(reservation)
            db.session.flush()
            db.session.add_all(
                [
                    RoomNight(
                        room_id=room_id,
                        night=night,
                        reservation_id=reservation.id,
                        rate_cents=rate,
                    )
                    for night, rate in zip(nights, rates)
                ]
            )
            db.session.commit()
            if status == "confirmed":
                from .customer_email import send_booking_confirmation
                send_booking_confirmation(reservation)
            return reservation
        except IntegrityError:
            # Someone else took that room a moment ago. Try again.
            db.session.rollback()
    raise BookingError("Sorry, those dates were just taken. Please search again.")


def _apply_status(reservation, new_status):
    if (
        new_status == "confirmed"
        and reservation.status == "pending"
        and reservation.expires_at is not None
        and reservation.expires_at.replace(tzinfo=timezone.utc) <= utcnow()
    ):
        raise BookingError("This booking hold has expired. Please create a new booking.")
    if new_status not in STATUS_TRANSITIONS:
        raise BookingError("Unknown reservation status.")
    if new_status not in STATUS_TRANSITIONS[reservation.status]:
        raise BookingError(
            "A "
            + reservation.status.replace("_", " ")
            + " reservation cannot become "
            + new_status.replace("_", " ")
            + "."
        )
    reservation.status = new_status
    if new_status in NON_BLOCKING:
        db.session.execute(
            delete(RoomNight).where(RoomNight.reservation_id == reservation.id)
        )
    if new_status == "confirmed":
        reservation.expires_at = None


def change_status(reservation, new_status, user=None, commit=True):
    """Change reservation status; optionally let the caller commit atomically."""
    _apply_status(reservation, new_status)
    if user is not None:
        record("reservation_" + new_status, user, reservation.reference)
    if commit:
        db.session.commit()
        if new_status == "confirmed":
            from .customer_email import send_booking_confirmation
            send_booking_confirmation(reservation)
    return reservation


def cancel_reservation(reservation, reason, user=None, now=None):
    _apply_status(reservation, "cancelled")
    reservation.cancelled_at = now or utcnow()
    reservation.cancel_reason = (reason or "").strip()[:255] or None
    if user is not None:
        record("reservation_cancelled", user, reservation.reference)
    db.session.commit()
    return reservation


def block_room(room, start_date, end_date, reason, user=None):
    """Take a room out of sale for maintenance. end_date is NOT included."""
    if end_date <= start_date:
        raise BookingError("The block must end after it starts.")
    if not (reason or "").strip():
        raise BookingError("Please give a reason for the block.")
    room_id = room.id
    try:
        block = RoomBlock(
            room_id=room_id,
            start_date=start_date,
            end_date=end_date,
            reason=reason.strip()[:255],
            created_by_id=user.id if user is not None else None,
        )
        db.session.add(block)
        db.session.flush()
        db.session.add_all(
            [
                RoomNight(room_id=room_id, night=night, block_id=block.id)
                for night in nights_between(start_date, end_date)
            ]
        )
        if user is not None:
            record(
                "room_block_created",
                user,
                "room " + str(room_id) + " " + str(start_date) + " to " + str(end_date),
            )
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise BookingError(
            "That room already has bookings or a block in those dates."
        )
    return block


def remove_block(block, user=None):
    db.session.execute(delete(RoomNight).where(RoomNight.block_id == block.id))
    if user is not None:
        record("room_block_removed", user, "block " + str(block.id))
    db.session.delete(block)
    db.session.commit()
