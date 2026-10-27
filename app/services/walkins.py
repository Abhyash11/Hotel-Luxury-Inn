"""Walk-in reservations: use the existing hotel calendar and status rules."""
from datetime import date
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models.hotel import Reservation, Room, RoomNight
from .hotel import (BookingError, available_rooms, change_status, new_reference,
                    nights_between, price_stay, release_expired_holds,
                    validate_dates, validate_party)


def register_walkin(*, room_id, check_in, check_out, adults, children,
                    guest_name, guest_email, guest_phone, staff):
    if check_in != date.today():
        raise BookingError("Walk-in check-in must start today.")
    validate_dates(check_in, check_out)
    guest_name = (guest_name or "").strip()
    guest_email = (guest_email or "").strip().lower()
    guest_phone = (guest_phone or "").strip()
    if not guest_name or len(guest_name) > 120:
        raise BookingError("Enter a guest name (maximum 120 characters).")
    if len(guest_email) > 254 or (guest_email and ("@" not in guest_email or " " in guest_email)):
        raise BookingError("Enter a valid email address or leave it blank.")
    if len(guest_phone) > 30:
        raise BookingError("Phone number is too long.")
    if not guest_email and not guest_phone:
        raise BookingError("Enter a phone number if the guest has no email.")
    if not isinstance(room_id, int) or not isinstance(adults, int) or not isinstance(children, int):
        raise BookingError("Invalid room or guest count.")
    for attempt in range(3):
        try:
            release_expired_holds()
            room = db.session.get(Room, room_id)
            if room is None or not room.active or not room.room_type.active:
                raise BookingError("This room is not available.")
            if room.housekeeping_status not in ("clean", "inspected"):
                raise BookingError("Choose a clean or inspected room.")
            validate_party(room.room_type, adults, children)
            if room.id not in [r.id for r in available_rooms(room.room_type_id, check_in, check_out)]:
                raise BookingError("This room is already booked or blocked for those dates.")
            rates = price_stay(room.room_type, check_in, check_out)
            reservation = Reservation(
                reference=new_reference(), user_id=None, room_type_id=room.room_type_id,
                room_id=room.id, check_in_date=check_in, check_out_date=check_out,
                adults=adults, children=children, guest_name=guest_name,
                guest_email=guest_email or "walkin-no-email@invalid.example",
                guest_phone=guest_phone or None, status="confirmed",
                total_cents=sum(rates), expires_at=None,
            )
            db.session.add(reservation)
            db.session.flush()
            db.session.add_all([
                RoomNight(room_id=room.id, night=night, reservation_id=reservation.id, rate_cents=rate)
                for night, rate in zip(nights_between(check_in, check_out), rates)
            ])
            db.session.flush()  # enforce unique room/night before changing status
            change_status(reservation, "checked_in", staff, commit=False)
            db.session.commit()
            return reservation
        except IntegrityError:
            db.session.rollback()
            if attempt == 2:
                raise BookingError("Room availability changed. Please try again.")
        except Exception:
            db.session.rollback()
            raise
    raise BookingError("Unable to register the walk-in guest.")
