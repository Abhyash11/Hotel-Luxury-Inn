from decimal import Decimal, InvalidOperation
from sqlalchemy import select
from ..extensions import db
from ..models.guest_payment import GuestPayment
from ..models.restaurant import RestaurantRoomCharge


class GuestAccountError(ValueError):
    pass


def account_summary(reservation):
    charges = db.session.scalars(select(RestaurantRoomCharge).where(
        RestaurantRoomCharge.reservation_id == reservation.id
    ).order_by(RestaurantRoomCharge.id)).all()
    payments = db.session.scalars(select(GuestPayment).where(
        GuestPayment.reservation_id == reservation.id
    ).order_by(GuestPayment.id)).all()
    room_total = reservation.total_cents
    food_total = sum(c.amount_cents for c in charges)
    paid_total = sum(p.amount_cents for p in payments)
    return dict(charges=charges, payments=payments, room_total=room_total,
                food_total=food_total, total=room_total + food_total,
                paid=paid_total, balance=room_total + food_total - paid_total)


def parse_payment_amount(raw):
    try:
        amount = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError):
        raise GuestAccountError("Enter a valid payment amount.")
    cents = amount * 100
    if not amount.is_finite() or cents != cents.to_integral_value() or cents <= 0 or cents > 999999999:
        raise GuestAccountError("Enter a positive amount with at most two decimal places.")
    return int(cents)


def record_guest_payment(reservation, amount_cents, method, received_by_id, reference=None):
    if reservation.status not in ("pending", "confirmed", "checked_in"):
        raise GuestAccountError("Payments cannot be added to this reservation status.")
    if method not in ("cash", "bank_transfer", "card", "other"):
        raise GuestAccountError("Invalid payment method.")
    if not isinstance(amount_cents, int) or isinstance(amount_cents, bool) or amount_cents <= 0:
        raise GuestAccountError("Invalid payment amount.")
    balance = account_summary(reservation)["balance"]
    if amount_cents > balance:
        raise GuestAccountError("Payment exceeds the outstanding balance. No payment was recorded.")
    payment = GuestPayment(reservation_id=reservation.id, amount_cents=amount_cents,
                           method=method, reference=(reference or "").strip()[:100] or None,
                           received_by_id=received_by_id)
    db.session.add(payment)
    db.session.commit()
    return payment
