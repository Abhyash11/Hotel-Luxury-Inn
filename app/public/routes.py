from flask import jsonify, redirect, render_template, request, session, url_for, flash, abort
from sqlalchemy import text, select
from datetime import date

from . import bp
from ..currency import SUPPORTED_CURRENCIES
from ..extensions import db
from ..models.hotel import RoomType, Reservation
from ..models.photo import HotelPhoto
from ..services.hotel import (
    BookingError, available_room_types, create_reservation
)


@bp.route("/")
def home():
    homepage_photo = HotelPhoto.query.filter_by(
        is_homepage=True
    ).order_by(HotelPhoto.id.desc()).first()

    return render_template(
        "home.html",
        homepage_photo=homepage_photo,
        today=date.today().isoformat(),
        room_photos=_room_photo_groups(),
    )


@bp.route("/health")
def health():
    """Hosting services call this to check the app and database are alive."""
    try:
        db.session.execute(text("SELECT 1"))
    except Exception:
        return jsonify(status="error", database="unavailable"), 503
    return jsonify(status="ok", database="ok")


@bp.route("/currency", methods=["POST"])
def set_currency():
    currency = request.form.get("currency", "").upper()

    if currency not in SUPPORTED_CURRENCIES:
        return "Unsupported currency", 400

    session["display_currency"] = currency
    return redirect(url_for("public.home"))


@bp.route("/rooms")
def search_rooms():
    results = []
    error = None
    check_in = request.args.get("check_in", "")
    check_out = request.args.get("check_out", "")
    adults = request.args.get("adults", "2")
    children = request.args.get("children", "0")

    if check_in or check_out:
        try:
            start = date.fromisoformat(check_in)
            end = date.fromisoformat(check_out)
            adult_count = int(adults)
            child_count = int(children)
            if adult_count < 1 or child_count < 0:
                raise ValueError("Invalid guest count")
            results = available_room_types(
                start, end, adult_count, child_count
            )
        except (ValueError, BookingError) as exc:
            error = str(exc) or "Please enter valid dates and guest counts."

    catalog = RoomType.query.filter_by(active=True).order_by(RoomType.id).all()
    return render_template(
        "public/rooms.html",
        room_photos=_room_photo_groups(),
        catalog=catalog,
        results=results,
        error=error,
        check_in=check_in,
        check_out=check_out,
        adults=adults,
        children=children,
        today=date.today().isoformat(),
    )


@bp.get("/rooms/<int:type_id>")
def room_detail(type_id):
    room_type = db.session.get(RoomType, type_id)
    if room_type is None or not room_type.active:
        abort(404)
    photos = HotelPhoto.query.filter_by(room_type_id=type_id).order_by(
        HotelPhoto.sort_order, HotelPhoto.id
    ).all()
    return render_template(
        "public/room_detail.html",
        room_type=room_type,
        photos=photos,
        today=date.today().isoformat(),
    )


@bp.route("/rooms/<int:type_id>/book", methods=["POST"])
def book_room(type_id):
    room_type = db.session.get(RoomType, type_id)
    if room_type is None:
        abort(404)

    try:
        start = date.fromisoformat(request.form["check_in"])
        end = date.fromisoformat(request.form["check_out"])
        adults = int(request.form["adults"])
        children = int(request.form.get("children", 0))

        name = request.form.get("guest_name", "").strip()
        email = request.form.get("guest_email", "").strip()

        if not name or not email or "@" not in email:
            raise BookingError("Please enter your name and a valid email.")

        reservation = create_reservation(
            room_type=room_type,
            check_in=start,
            check_out=end,
            adults=adults,
            children=children,
            guest_name=name,
            guest_email=email,
            guest_phone=request.form.get("guest_phone"),
            special_requests=request.form.get("special_requests"),
            status="pending",
        )

        session["last_reservation_id"] = reservation.id
        return redirect(url_for("public.booking_confirmation"))

    except (ValueError, KeyError, BookingError) as exc:
        db.session.rollback()
        flash(str(exc) or "Please check your booking details.", "danger")
        return redirect(url_for("public.search_rooms"))


@bp.route("/booking/confirmation")
def booking_confirmation():
    reservation_id = session.get("last_reservation_id")
    if reservation_id is None:
        return redirect(url_for("public.search_rooms"))

    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None:
        abort(404)

    return render_template(
        "public/confirmation.html",
        reservation=reservation,
    )


def _room_photo_groups():
    """Group uploaded photos by room type for the booking page."""
    groups = {}
    photos = HotelPhoto.query.filter(
        HotelPhoto.room_type_id.isnot(None)
    ).order_by(
        HotelPhoto.sort_order,
        HotelPhoto.id
    ).all()

    for photo in photos:
        groups.setdefault(photo.room_type_id, []).append(photo)

    return groups
