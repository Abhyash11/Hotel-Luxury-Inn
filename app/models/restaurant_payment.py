from ..extensions import db
from .base import TimestampMixin

class RestaurantPayment(TimestampMixin, db.Model):
    __tablename__ = "restaurant_payments"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("restaurant_orders.id"), nullable=False, unique=True)
    received_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    method = db.Column(db.String(20), nullable=False, default="cash")
    amount_cents = db.Column(db.Integer, nullable=False)
    cash_received_cents = db.Column(db.Integer, nullable=False)
    change_cents = db.Column(db.Integer, nullable=False)
    order = db.relationship("RestaurantOrder", backref=db.backref("payment", uselist=False))
    received_by = db.relationship("User")
    __table_args__ = (
        db.CheckConstraint("method = 'cash'", name="ck_restaurant_payment_method"),
        db.CheckConstraint("amount_cents >= 0", name="ck_restaurant_payment_amount"),
        db.CheckConstraint("cash_received_cents >= amount_cents", name="ck_restaurant_payment_received"),
        db.CheckConstraint("change_cents = cash_received_cents - amount_cents", name="ck_restaurant_payment_change"),
    )
