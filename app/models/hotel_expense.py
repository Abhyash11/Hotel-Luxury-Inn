from ..extensions import db
from .base import TimestampMixin


class HotelExpense(TimestampMixin, db.Model):
    __tablename__ = "hotel_expenses"

    id = db.Column(db.Integer, primary_key=True)
    description = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    amount_cents = db.Column(db.Integer, nullable=False)
    expense_date = db.Column(db.Date, nullable=False, index=True)
    created_by_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
    )

    __table_args__ = (
        db.CheckConstraint(
            "amount_cents > 0",
            name="ck_hotel_expenses_positive",
        ),
    )
