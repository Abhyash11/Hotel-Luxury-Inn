from datetime import date
from decimal import Decimal

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, select

from . import bp
from .forms import BlockForm, RatePeriodForm, RoomForm, RoomTypeForm
from ..services.permissions import allowed
from ..auth.decorators import roles_required, permission_required
from ..extensions import db
from ..models.hotel import RatePeriod, Room, RoomBlock, RoomNight, RoomType, Reservation, HOUSEKEEPING_STATUSES
from ..models.user import ROLE_ADMIN, ROLE_MANAGER, ROLE_RECEPTION
from ..services.audit import record
from ..models.base import utcnow
from ..services.hotel import BookingError, block_room, remove_block, change_status

MANAGE = (ROLE_ADMIN, ROLE_MANAGER)


def _me():
    return current_user._get_current_object()


def _cents(value):
    return int((Decimal(value) * 100).to_integral_value())


def _dollars(cents):
    return (Decimal(cents) / 100).quantize(Decimal("0.01"))


@bp.app_template_filter("money")
def money(cents):
    if cents is None:
        return ""
    code = current_app.config.get("CURRENCY", "USD")
    return code + " " + "{:,.2f}".format(_dollars(cents))


# ---------- room types ----------


def _fill_type(room_type, form):
    room_type.name = form.name.data.strip()
    room_type.description = (form.description.data or "").strip() or None
    room_type.amenities = (form.amenities.data or "").strip() or None
    room_type.base_rate_cents = _cents(form.base_rate.data)
    room_type.max_adults = form.max_adults.data
    room_type.max_guests = form.max_guests.data


@bp.route("/hotel/types")
@roles_required(*MANAGE)
def room_types():
    types = db.session.scalars(select(RoomType).order_by(RoomType.name)).all()
    counts = dict(
        db.session.execute(
            select(Room.room_type_id, func.count())
            .where(Room.active.is_(True))
            .group_by(Room.room_type_id)
        ).all()
    )
    return render_template("admin/hotel/types.html", types=types, counts=counts)


@bp.route("/hotel/types/new", methods=["GET", "POST"])
@roles_required(*MANAGE)
def room_type_new():
    form = RoomTypeForm()
    if form.validate_on_submit():
        room_type = RoomType()
        _fill_type(room_type, form)
        db.session.add(room_type)
        db.session.flush()
        record("room_type_created", _me(), room_type.name)
        db.session.commit()
        flash("Room type created.", "success")
        return redirect(url_for("admin.room_types"))
    return render_template(
        "admin/hotel/form.html",
        form=form,
        title="New room type",
        back=url_for("admin.room_types"),
    )


@bp.route("/hotel/types/<int:type_id>/edit", methods=["GET", "POST"])
@roles_required(*MANAGE)
def room_type_edit(type_id):
    room_type = db.get_or_404(RoomType, type_id)
    form = RoomTypeForm(obj=room_type, editing_id=room_type.id)
    if request.method == "GET":
        form.base_rate.data = _dollars(room_type.base_rate_cents)
    if form.validate_on_submit():
        _fill_type(room_type, form)
        record("room_type_updated", _me(), room_type.name)
        db.session.commit()
        flash("Room type saved.", "success")
        return redirect(url_for("admin.room_types"))
    return render_template(
        "admin/hotel/form.html",
        form=form,
        title="Edit room type",
        back=url_for("admin.room_types"),
    )


@bp.route("/hotel/types/<int:type_id>/toggle", methods=["POST"])
@roles_required(*MANAGE)
def room_type_toggle(type_id):
    room_type = db.get_or_404(RoomType, type_id)
    room_type.active = not room_type.active
    record(
        "room_type_activated" if room_type.active else "room_type_deactivated",
        _me(),
        room_type.name,
    )
    db.session.commit()
    flash(
        "Room type restored." if room_type.active else "Room type deactivated.",
        "success",
    )
    return redirect(url_for("admin.room_types"))


# ---------- rooms ----------


def _fill_room(room, form):
    room.room_number = form.room_number.data.strip()
    room.floor = form.floor.data
    room.room_type_id = form.room_type_id.data
    room.notes = (form.notes.data or "").strip() or None


@bp.route("/hotel/rooms")
@roles_required(*MANAGE)
def rooms():
    rows = db.session.execute(
        select(Room, RoomType)
        .join(RoomType, Room.room_type_id == RoomType.id)
        .order_by(Room.room_number)
    ).all()
    return render_template("admin/hotel/rooms.html", rows=rows)


@bp.route("/hotel/rooms/new", methods=["GET", "POST"])
@roles_required(*MANAGE)
def room_new():
    has_types = db.session.scalar(
        select(func.count()).select_from(RoomType).where(RoomType.active.is_(True))
    )
    if not has_types:
        flash("Create a room type first.", "info")
        return redirect(url_for("admin.room_type_new"))
    form = RoomForm()
    if form.validate_on_submit():
        room = Room()
        _fill_room(room, form)
        db.session.add(room)
        db.session.flush()
        record("room_created", _me(), room.room_number)
        db.session.commit()
        flash("Room added.", "success")
        return redirect(url_for("admin.rooms"))
    return render_template(
        "admin/hotel/form.html",
        form=form,
        title="New room",
        back=url_for("admin.rooms"),
    )


@bp.route("/hotel/rooms/<int:room_id>/edit", methods=["GET", "POST"])
@roles_required(*MANAGE)
def room_edit(room_id):
    room = db.get_or_404(Room, room_id)
    form = RoomForm(obj=room, editing_id=room.id, keep_type_id=room.room_type_id)
    if form.validate_on_submit():
        _fill_room(room, form)
        record("room_updated", _me(), room.room_number)
        db.session.commit()
        flash("Room saved.", "success")
        return redirect(url_for("admin.rooms"))
    return render_template(
        "admin/hotel/form.html",
        form=form,
        title="Edit room " + room.room_number,
        back=url_for("admin.rooms"),
    )


@bp.route("/hotel/rooms/<int:room_id>/toggle", methods=["POST"])
@roles_required(*MANAGE)
def room_toggle(room_id):
    room = db.get_or_404(Room, room_id)
    if room.active:
        upcoming = db.session.scalar(
            select(func.count())
            .select_from(RoomNight)
            .where(
                RoomNight.room_id == room.id,
                RoomNight.night >= date.today(),
                RoomNight.reservation_id.is_not(None),
            )
        )
        if upcoming:
            flash(
                "Room "
                + room.room_number
                + " has upcoming booked nights. Move or cancel those bookings first.",
                "danger",
            )
            return redirect(url_for("admin.rooms"))
    room.active = not room.active
    record(
        "room_activated" if room.active else "room_deactivated",
        _me(),
        room.room_number,
    )
    db.session.commit()
    flash("Room restored." if room.active else "Room deactivated.", "success")
    return redirect(url_for("admin.rooms"))


# ---------- seasonal prices ----------


@bp.route("/hotel/types/<int:type_id>/rates", methods=["GET", "POST"])
@roles_required(*MANAGE)
def rate_periods(type_id):
    room_type = db.get_or_404(RoomType, type_id)
    form = RatePeriodForm()
    if form.validate_on_submit():
        db.session.add(
            RatePeriod(
                room_type_id=room_type.id,
                name=form.name.data.strip(),
                start_date=form.start_date.data,
                end_date=form.end_date.data,
                nightly_rate_cents=_cents(form.nightly_rate.data),
            )
        )
        record("rate_period_created", _me(), room_type.name + ": " + form.name.data)
        db.session.commit()
        flash("Seasonal price added.", "success")
        return redirect(url_for("admin.rate_periods", type_id=room_type.id))
    periods = db.session.scalars(
        select(RatePeriod)
        .where(RatePeriod.room_type_id == room_type.id)
        .order_by(RatePeriod.start_date)
    ).all()
    return render_template(
        "admin/hotel/rates.html", room_type=room_type, form=form, periods=periods
    )


@bp.route("/hotel/rates/<int:period_id>/delete", methods=["POST"])
@roles_required(*MANAGE)
def rate_period_delete(period_id):
    period = db.get_or_404(RatePeriod, period_id)
    type_id = period.room_type_id
    record("rate_period_deleted", _me(), period.name)
    db.session.delete(period)
    db.session.commit()
    flash("Seasonal price removed. Existing bookings keep their price.", "success")
    return redirect(url_for("admin.rate_periods", type_id=type_id))


# ---------- maintenance blocks ----------


@bp.route("/hotel/blocks", methods=["GET", "POST"])
@roles_required(*MANAGE)
def room_blocks():
    form = BlockForm()
    if form.validate_on_submit():
        room = db.get_or_404(Room, form.room_id.data)
        try:
            block_room(
                room,
                form.start_date.data,
                form.end_date.data,
                form.reason.data,
                _me(),
            )
        except BookingError as error:
            flash(str(error), "danger")
        else:
            flash("Room blocked.", "success")
            return redirect(url_for("admin.room_blocks"))
    blocks = db.session.scalars(
        select(RoomBlock)
        .where(RoomBlock.end_date >= date.today())
        .order_by(RoomBlock.start_date)
    ).all()
    numbers = {r.id: r.room_number for r in db.session.scalars(select(Room)).all()}
    return render_template(
        "admin/hotel/blocks.html", form=form, blocks=blocks, numbers=numbers
    )


@bp.route("/hotel/blocks/<int:block_id>/remove", methods=["POST"])
@roles_required(*MANAGE)
def room_block_remove(block_id):
    block = db.get_or_404(RoomBlock, block_id)
    remove_block(block, _me())
    flash("Block removed. The room is back on sale.", "success")
    return redirect(url_for("admin.room_blocks"))


# ---------- front desk and housekeeping ----------

FRONT_DESK = (ROLE_ADMIN, ROLE_MANAGER, ROLE_RECEPTION)


@bp.route("/hotel/reservations")
@roles_required(*FRONT_DESK)
def staff_reservations():
    reservations = db.session.scalars(
        select(Reservation)
        .where(Reservation.status.in_((
            "pending", "confirmed", "checked_in"
        )))
        .order_by(Reservation.check_in_date, Reservation.id)
    ).all()
    return render_template(
        "admin/hotel/reservations.html",
        reservations=reservations,
        can_view_identity=allowed(current_user, "guest_identity_view"),
    )


@bp.route("/hotel/reservations/<int:reservation_id>/<action>", methods=["POST"])
@roles_required(*FRONT_DESK)
def staff_reservation_action(reservation_id, action):
    reservation = db.get_or_404(Reservation, reservation_id)
    transitions = {
        "confirm": ("pending", "confirmed"),
        "check-in": ("confirmed", "checked_in"),
        "check-out": ("checked_in", "checked_out"),
    }

    if action not in transitions:
        abort(404)

    expected, new_status = transitions[action]

    if reservation.status != expected:
        flash("This reservation cannot be changed to that status.", "danger")
        return redirect(url_for("admin.staff_reservations"))

    today = date.today()

    if action == "check-in":
        if not (reservation.check_in_date <= today < reservation.check_out_date):
            flash("Guest check-in is not allowed outside the stay dates.", "danger")
            return redirect(url_for("admin.staff_reservations"))
        if not reservation.room.active or reservation.room.housekeeping_status not in ("clean", "inspected"):
            flash("Room is not ready for check-in.", "danger")
            return redirect(url_for("admin.staff_reservations"))

    if action == "check-out":
        from ..services.guest_account import account_summary
        if account_summary(reservation)["balance"] != 0:
            flash("Settle the guest account balance before checkout.", "danger")
            return redirect(url_for("admin.guest_account", reservation_id=reservation.id))
        if today < reservation.check_in_date:
            flash("Cannot check out before the stay begins.", "danger")
            return redirect(url_for("admin.staff_reservations"))

    try:
        change_status(reservation, new_status, _me(), commit=False)
        if action == "check-in":
            reservation.actual_check_in_at = utcnow()
        elif action == "check-out":
            reservation.actual_check_out_at = utcnow()
        if action == "check-out":
            reservation.room.housekeeping_status = "dirty"
            record("room_marked_dirty", _me(), reservation.room.room_number)
        db.session.commit()
        flash("Reservation updated successfully.", "success")
    except BookingError as error:
        db.session.rollback()
        flash(str(error), "danger")

    return redirect(url_for("admin.staff_reservations"))


@bp.route("/hotel/housekeeping")
@permission_required("housekeeping")
def housekeeping():
    rooms = db.session.scalars(
        select(Room).order_by(Room.room_number)
    ).all()
    return render_template(
        "admin/hotel/housekeeping.html",
        rooms=rooms,
        statuses=HOUSEKEEPING_STATUSES,
    )


@bp.route("/hotel/housekeeping/<int:room_id>", methods=["POST"])
@permission_required("housekeeping")
def housekeeping_update(room_id):
    room = db.get_or_404(Room, room_id)
    status = request.form.get("status", "")

    if status not in HOUSEKEEPING_STATUSES:
        flash("Invalid housekeeping status.", "danger")
        return redirect(url_for("admin.housekeeping"))

    room.housekeeping_status = status
    record("housekeeping_updated", _me(), room.room_number + ": " + status)
    db.session.commit()
    flash("Housekeeping status updated.", "success")
    return redirect(url_for("admin.housekeeping"))


@bp.app_template_filter("nepal_time")
def nepal_time(value):
    """Show stored UTC timestamps in Nepal Standard Time, never guess missing events."""
    if value is None:
        return "Not recorded"
    from datetime import timezone, timedelta
    nepal = timezone(timedelta(hours=5, minutes=45))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(nepal).strftime("%d %b %Y, %I:%M:%S %p NPT")
