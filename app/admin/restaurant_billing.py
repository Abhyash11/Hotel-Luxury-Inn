from decimal import Decimal, InvalidOperation
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from . import bp
from ..auth.decorators import roles_required
from ..extensions import db
from ..models.hotel import Reservation
from ..models.restaurant import RestaurantOrder, RestaurantRoomCharge
from ..models.restaurant_payment import RestaurantPayment
from ..services.restaurant_billing import CashPaymentError, record_cash_payment

CASHIER = ("admin", "manager", "restaurant_staff")
FRONT_DESK = ("admin", "manager", "receptionist")

@bp.get("/restaurant/orders/<int:order_id>/bill")
@roles_required(*CASHIER)
def restaurant_print_bill(order_id):
    return render_template("admin/restaurant/bill.html",
        order=db.get_or_404(RestaurantOrder, order_id))

@bp.route("/restaurant/orders/<int:order_id>/cash", methods=["GET", "POST"])
@roles_required(*CASHIER)
def restaurant_cash_payment(order_id):
    order = db.get_or_404(RestaurantOrder, order_id)
    if order.room_charge:
        flash("This bill has already been charged to the guest room.", "warning")
        return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))
    if order.payment:
        return redirect(url_for("admin.restaurant_cash_receipt", order_id=order.id))
    if order.status != "served":
        flash("Serve the order before collecting cash.", "warning")
        return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))
    if request.method == "POST":
        try:
            value = Decimal(request.form.get("cash_received", ""))
            cents = value * 100
            if not value.is_finite() or value < 0 or cents != cents.to_integral_value() or cents > 999999999:
                raise ValueError()
            record_cash_payment(order=order, received_by_id=current_user.id,
                                cash_received_cents=int(cents))
            flash("Cash payment recorded.", "success")
            return redirect(url_for("admin.restaurant_cash_receipt", order_id=order.id))
        except (InvalidOperation, ValueError, CashPaymentError) as exc:
            db.session.rollback()
            flash("Payment not recorded. Check the amount and order status.", "danger")
    return render_template("admin/restaurant/cash.html", order=order)

@bp.get("/restaurant/orders/<int:order_id>/receipt")
@roles_required(*CASHIER)
def restaurant_cash_receipt(order_id):
    order = db.get_or_404(RestaurantOrder, order_id)
    payment = RestaurantPayment.query.filter_by(order_id=order.id).first()
    if payment is None:
        abort(404)
    return render_template("admin/restaurant/receipt.html", order=order, payment=payment)

@bp.route("/restaurant/orders/<int:order_id>/demo-payment", methods=["GET", "POST"])
@roles_required(*CASHIER)
def restaurant_demo_payment(order_id):
    order = db.get_or_404(RestaurantOrder, order_id)
    provider = request.values.get("provider", "").lower()
    if provider not in ("esewa", "khalti"):
        abort(400)
    if order.status != "served" or order.payment is not None:
        flash("Demo is only available for served, unpaid orders.", "warning")
        return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))
    if request.method == "POST":
        flash("Demo completed. No money transferred. Order remains unpaid.", "info")
        return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))
    return render_template("admin/restaurant/demo_payment.html",
                           order=order, provider=provider)

@bp.get("/hotel/reservations/<int:reservation_id>/print")
@roles_required(*FRONT_DESK)
def hotel_print_confirmation(reservation_id):
    reservation = db.get_or_404(Reservation, reservation_id)
    return render_template("admin/hotel/print_confirmation.html", reservation=reservation)


@bp.post("/restaurant/orders/<int:order_id>/charge-to-room")
@roles_required(*CASHIER)
def restaurant_charge_to_room(order_id):
    order = db.get_or_404(RestaurantOrder, order_id)
    if (order.order_type != "room_service" or order.reservation is None
            or order.reservation.status != "checked_in" or order.status != "served"
            or order.payment is not None or order.room_charge is not None):
        flash("Cannot charge this order to a room. Check guest status and payment.", "danger")
        return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))
    charge = RestaurantRoomCharge(order_id=order.id, reservation_id=order.reservation_id,
                                  amount_cents=order.total_cents, posted_by_id=current_user.id)
    try:
        db.session.add(charge)
        db.session.commit()
        flash("Restaurant bill charged to guest room. Payment is still outstanding.", "success")
    except Exception:
        db.session.rollback()
        flash("Room charge could not be posted. No payment was recorded.", "danger")
    return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))
