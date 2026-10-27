from ..extensions import db
from .base import TimestampMixin

HOUSEKEEPING_STATUSES = ("clean", "dirty", "cleaning", "inspected")
RESERVATION_STATUSES = (
    "pending",
    "confirmed",
    "checked_in",
    "checked_out",
    "cancelled",
    "no_show",
)


def _in(column, values):
    return column + " IN (" + ", ".join("'" + v + "'" for v in values) + ")"


class RoomType(TimestampMixin, db.Model):
    __tablename__ = "room_types"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    description = db.Column(db.Text)
    amenities = db.Column(db.Text)
    base_rate_cents = db.Column(db.Integer, nullable=False)
    max_adults = db.Column(db.Integer, nullable=False, default=2)
    max_guests = db.Column(db.Integer, nullable=False, default=2)
    active = db.Column(db.Boolean, nullable=False, default=True)

    rooms = db.relationship("Room", back_populates="room_type")

    __table_args__ = (
        db.CheckConstraint("base_rate_cents >= 0", name="ck_room_types_rate"),
        db.CheckConstraint("max_adults >= 1", name="ck_room_types_adults"),
        db.CheckConstraint("max_guests >= max_adults", name="ck_room_types_guests"),
    )


class Room(TimestampMixin, db.Model):
    __tablename__ = "rooms"

    id = db.Column(db.Integer, primary_key=True)
    room_number = db.Column(db.String(10), unique=True, nullable=False)
    floor = db.Column(db.Integer)
    room_type_id = db.Column(
        db.Integer, db.ForeignKey("room_types.id"), nullable=False, index=True
    )
    active = db.Column(db.Boolean, nullable=False, default=True)
    housekeeping_status = db.Column(db.String(20), nullable=False, default="clean")
    notes = db.Column(db.String(255))

    room_type = db.relationship("RoomType", back_populates="rooms")

    __table_args__ = (
        db.CheckConstraint(
            _in("housekeeping_status", HOUSEKEEPING_STATUSES),
            name="ck_rooms_housekeeping",
        ),
    )


class RatePeriod(TimestampMixin, db.Model):
    """A seasonal nightly price. end_date is NOT included."""

    __tablename__ = "rate_periods"

    id = db.Column(db.Integer, primary_key=True)
    room_type_id = db.Column(
        db.Integer, db.ForeignKey("room_types.id"), nullable=False, index=True
    )
    name = db.Column(db.String(80), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    nightly_rate_cents = db.Column(db.Integer, nullable=False)

    __table_args__ = (
        db.CheckConstraint("end_date > start_date", name="ck_rate_periods_dates"),
        db.CheckConstraint("nightly_rate_cents >= 0", name="ck_rate_periods_rate"),
    )


class RoomBlock(TimestampMixin, db.Model):
    """Maintenance block. end_date is NOT included."""

    __tablename__ = "room_blocks"

    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(
        db.Integer, db.ForeignKey("rooms.id"), nullable=False, index=True
    )
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        db.CheckConstraint("end_date > start_date", name="ck_room_blocks_dates"),
    )


class Reservation(TimestampMixin, db.Model):
    """check_in_date is included, check_out_date is NOT (half-open range)."""

    __tablename__ = "reservations"

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(16), unique=True, nullable=False, index=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    room_type_id = db.Column(
        db.Integer, db.ForeignKey("room_types.id"), nullable=False, index=True
    )
    room_id = db.Column(
        db.Integer, db.ForeignKey("rooms.id"), nullable=False, index=True
    )
    check_in_date = db.Column(db.Date, nullable=False, index=True)
    check_out_date = db.Column(db.Date, nullable=False)
    adults = db.Column(db.Integer, nullable=False)
    children = db.Column(db.Integer, nullable=False, default=0)
    guest_name = db.Column(db.String(120), nullable=False)
    guest_email = db.Column(db.String(254), nullable=False)
    guest_phone = db.Column(db.String(30))
    special_requests = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    total_cents = db.Column(db.Integer, nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True))
    actual_check_in_at = db.Column(db.DateTime(timezone=True))
    actual_check_out_at = db.Column(db.DateTime(timezone=True))
    cancelled_at = db.Column(db.DateTime(timezone=True))
    cancel_reason = db.Column(db.String(255))

    room = db.relationship("Room")
    room_type = db.relationship("RoomType")

    __table_args__ = (
        db.CheckConstraint(
            "check_out_date > check_in_date", name="ck_reservations_dates"
        ),
        db.CheckConstraint("adults >= 1", name="ck_reservations_adults"),
        db.CheckConstraint("children >= 0", name="ck_reservations_children"),
        db.CheckConstraint("total_cents >= 0", name="ck_reservations_total"),
        db.CheckConstraint(
            _in("status", RESERVATION_STATUSES), name="ck_reservations_status"
        ),
    )


class RoomNight(db.Model):
    """One sticker on the wall calendar: a room is taken on one night.

    The UNIQUE rule below is what makes double-booking impossible.
    """

    __tablename__ = "room_nights"

    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id"), nullable=False)
    night = db.Column(db.Date, nullable=False)
    reservation_id = db.Column(
        db.Integer,
        db.ForeignKey("reservations.id", ondelete="CASCADE"),
        index=True,
    )
    block_id = db.Column(
        db.Integer, db.ForeignKey("room_blocks.id", ondelete="CASCADE"), index=True
    )
    rate_cents = db.Column(db.Integer)

    __table_args__ = (
        db.UniqueConstraint("room_id", "night", name="uq_room_nights_room_night"),
        db.CheckConstraint(
            "(reservation_id IS NOT NULL AND block_id IS NULL) OR "
            "(reservation_id IS NULL AND block_id IS NOT NULL)",
            name="ck_room_nights_one_owner",
        ),
    )
