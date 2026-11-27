from datetime import date
from decimal import Decimal, InvalidOperation

from flask import abort, flash, redirect, render_template, request, url_for
from sqlalchemy import func, select

from . import bp
from ..auth.decorators import roles_required
from ..extensions import db
from ..models.guest_payment import GuestPayment
from ..models.hotel import Reservation
from ..models.hotel_expense import HotelExpense
from ..models.restaurant_payment import RestaurantPayment
from ..models.restaurant import RestaurantRoomCharge
from ..models.user import ROLE_ADMIN, ROLE_MANAGER


@bp.route("/finance", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_MANAGER)
def hotel_finance():
    if request.method == "POST":
        from flask_login import current_user

        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        amount_text = request.form.get("amount", "").strip()
        date_text = request.form.get("expense_date", "").strip()

        try:
            amount = Decimal(amount_text)
            cents = amount * 100

            if (
                not amount.is_finite()
                or amount <= 0
                or cents != cents.to_integral_value()
                or cents > 999999999999
            ):
                raise ValueError()

            amount_cents = int(cents)
            expense_date = date.fromisoformat(date_text)
        except (ValueError, InvalidOperation):
            abort(400)

        if not description or len(description) > 200:
            abort(400)

        if category not in (
            "utilities",
            "maintenance",
            "salary",
            "supplies",
            "other",
        ):
            abort(400)

        expense = HotelExpense(
            description=description,
            category=category,
            amount_cents=amount_cents,
            expense_date=expense_date,
            created_by_id=current_user.id,
        )

        db.session.add(expense)
        db.session.commit()

        flash("Hotel expense recorded.", "success")
        return redirect(url_for("admin.hotel_finance"))

    room_revenue = db.session.scalar(
        select(func.coalesce(func.sum(Reservation.total_cents), 0))
        .where(
            Reservation.status.in_(
                ("confirmed", "checked_in", "checked_out")
            )
        )
    ) or 0
    income = db.session.scalar(
        select(func.coalesce(func.sum(GuestPayment.amount_cents), 0))
    ) or 0


    restaurant_cash_collected = db.session.scalar(
        select(func.coalesce(func.sum(RestaurantPayment.amount_cents), 0))
    ) or 0

    restaurant_room_charges = db.session.scalar(
        select(func.coalesce(func.sum(RestaurantRoomCharge.amount_cents), 0))
    ) or 0

    total_collections = income + restaurant_cash_collected

    expenses = db.session.scalar(
        select(func.coalesce(func.sum(HotelExpense.amount_cents), 0))
    ) or 0

    payments = db.session.scalars(
        select(GuestPayment).order_by(GuestPayment.created_at)
    ).all()

    expense_records = db.session.scalars(
        select(HotelExpense).order_by(
            HotelExpense.expense_date.desc()
        )
    ).all()

    monthly = {}

    for payment in payments:
        month = payment.created_at.strftime("%Y-%m")
        monthly.setdefault(month, {"income": 0, "restaurant_cash": 0, "expenses": 0})
        monthly[month]["income"] += payment.amount_cents

    restaurant_payments = db.session.scalars(
        select(RestaurantPayment).order_by(RestaurantPayment.created_at)
    ).all()

    for payment in restaurant_payments:
        month = payment.created_at.strftime("%Y-%m")
        monthly.setdefault(
            month, {"income": 0, "restaurant_cash": 0, "expenses": 0}
        )
        monthly[month]["restaurant_cash"] += payment.amount_cents

    for expense in expense_records:
        month = expense.expense_date.strftime("%Y-%m")
        monthly.setdefault(month, {"income": 0, "restaurant_cash": 0, "expenses": 0})
        monthly[month]["expenses"] += expense.amount_cents

    chart = [
        {
            "month": month,
            "income": values["income"] / 100,
            "restaurant_cash": values["restaurant_cash"] / 100,
            "total_collections": (
                values["income"] + values["restaurant_cash"]
            ) / 100,
            "expenses": values["expenses"] / 100,
        }
        for month, values in sorted(monthly.items())
    ]

    return render_template(
        "admin/hotel/finance.html",
        room_revenue=room_revenue,
        income=income,
        expenses=expenses,
        restaurant_cash_collected=restaurant_cash_collected,
        restaurant_room_charges=restaurant_room_charges,
        total_collections=total_collections,
        net=income - expenses,
        chart=chart,
        expense_records=expense_records,
        today=date.today(),
    )

