from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models.restaurant_payment import RestaurantPayment

class CashPaymentError(ValueError):
    pass

def record_cash_payment(*, order, received_by_id, cash_received_cents):
    if order.status != "served":
        raise CashPaymentError("Only served orders can be paid.")
    if type(cash_received_cents) is not int or cash_received_cents < 0:
        raise CashPaymentError("Invalid cash amount.")
    if db.session.query(RestaurantPayment.id).filter_by(order_id=order.id).first():
        raise CashPaymentError("Order already paid.")
    if cash_received_cents < order.total_cents:
        raise CashPaymentError("Insufficient cash.")
    payment = RestaurantPayment(
        order_id=order.id, received_by_id=received_by_id,
        method="cash", amount_cents=order.total_cents,
        cash_received_cents=cash_received_cents,
        change_cents=cash_received_cents-order.total_cents,
    )
    db.session.add(payment)
    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise CashPaymentError("Payment already recorded or could not be saved.") from exc
    return payment
