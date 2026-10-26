from datetime import date

from flask import render_template
from flask_login import current_user
from sqlalchemy import func, select

from . import bp
from ..auth.decorators import roles_required
from ..extensions import db
from ..models.hotel import Reservation, Room
from ..models.restaurant import RestaurantOrder
from ..models.restaurant_payment import RestaurantPayment
from ..models.user import STAFF_ROLES


@bp.route("/")
@roles_required(*STAFF_ROLES)
def dashboard():
    role = current_user.role
    today = date.today()
    stats = {}

    if role in ("admin", "manager", "receptionist"):
        stats["arrivals"] = db.session.scalar(
            select(func.count(Reservation.id)).where(
                Reservation.check_in_date == today,
                Reservation.status.in_(("confirmed", "checked_in")),
            )
        ) or 0

        stats["departures"] = db.session.scalar(
            select(func.count(Reservation.id)).where(
                Reservation.check_out_date == today,
                Reservation.status.in_(("checked_in", "checked_out")),
            )
        ) or 0

        stats["pending_reservations"] = db.session.scalar(
            select(func.count(Reservation.id)).where(
                Reservation.status == "pending"
            )
        ) or 0

        stats["rooms_needing_cleaning"] = db.session.scalar(
            select(func.count(Room.id)).where(
                Room.housekeeping_status.in_(("dirty", "cleaning"))
            )
        ) or 0

    if role in ("admin", "manager", "restaurant_staff", "kitchen_staff"):
        for key, statuses in (
            ("open_orders", ("open",)),
            ("kitchen_orders", ("submitted", "preparing")),
            ("ready_orders", ("ready",)),
            ("unpaid_served_orders", ("served",)),
        ):
            query = select(func.count(RestaurantOrder.id)).where(
                RestaurantOrder.status.in_(statuses)
            )
            if key == "unpaid_served_orders":
                query = query.outerjoin(RestaurantPayment).where(
                    RestaurantPayment.id.is_(None)
                )
            stats[key] = db.session.scalar(query) or 0

    if role in ("admin", "manager"):
        stats["cash_collected_cents"] = db.session.scalar(
            select(func.coalesce(func.sum(RestaurantPayment.amount_cents), 0))
        ) or 0

    return render_template("admin/dashboard.html", stats=stats, today=today)
