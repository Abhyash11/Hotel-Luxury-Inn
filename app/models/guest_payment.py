from ..extensions import db
from .base import TimestampMixin


class GuestPayment(TimestampMixin, db.Model):
    """Money actually received against a reservation, not a restaurant cash sale."""
    __tablename__ = "guest_payments"
    id = db.Column(db.Integer, primary_key=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id"), nullable=False, index=True)
    amount_cents = db.Column(db.Integer, nullable=False)
    method = db.Column(db.String(20), nullable=False)
    reference = db.Column(db.String(100))
    received_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    reservation = db.relationship("Reservation", backref="guest_payments")
    __table_args__ = (
        db.CheckConstraint("amount_cents > 0", name="ck_guest_payments_positive"),
        db.CheckConstraint("method IN ('cash', 'bank_transfer', 'card', 'other')", name="ck_guest_payments_method"),
    )
