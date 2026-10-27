from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user
from . import bp
from ..auth.decorators import roles_required
from ..extensions import db
from ..models.hotel import Reservation
from ..services.guest_account import (GuestAccountError, account_summary,
                                      parse_payment_amount, record_guest_payment)

FRONT_DESK = ("admin", "manager", "receptionist")


@bp.get("/hotel/reservations/<int:reservation_id>/account")
@roles_required(*FRONT_DESK)
def guest_account(reservation_id):
    reservation = db.get_or_404(Reservation, reservation_id)
    return render_template("admin/hotel/guest_account.html", reservation=reservation,
                           account=account_summary(reservation))


@bp.post("/hotel/reservations/<int:reservation_id>/payments")
@roles_required(*FRONT_DESK)
def guest_account_payment(reservation_id):
    reservation = db.get_or_404(Reservation, reservation_id)
    try:
        record_guest_payment(reservation, parse_payment_amount(request.form.get("amount", "")),
                             request.form.get("method", ""), current_user.id,
                             request.form.get("reference", ""))
        flash("Guest payment recorded successfully.", "success")
    except GuestAccountError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    return redirect(url_for("admin.guest_account", reservation_id=reservation.id))


@bp.get("/hotel/reservations/<int:reservation_id>/invoice")
@roles_required(*FRONT_DESK)
def guest_account_invoice(reservation_id):
    reservation = db.get_or_404(Reservation, reservation_id)
    return render_template("admin/hotel/guest_invoice.html", reservation=reservation,
                           account=account_summary(reservation))
