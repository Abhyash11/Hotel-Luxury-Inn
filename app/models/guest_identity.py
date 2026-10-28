"""Guest identity records linked to hotel reservations."""

from ..extensions import db
from .base import TimestampMixin


IDENTITY_STATUSES = (
    "not_submitted",
    "submitted",
    "verified",
    "rejected",
)


class GuestIdentity(TimestampMixin, db.Model):
    __tablename__ = "guest_identities"

    id = db.Column(db.Integer, primary_key=True)

    reservation_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "reservations.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    full_name = db.Column(
        db.String(120),
        nullable=False,
    )

    document_type = db.Column(
        db.String(40),
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="not_submitted",
    )

    reservation = db.relationship(
        "Reservation",
        backref=db.backref(
            "guest_identities",
            lazy="select",
            cascade="all, delete-orphan",
            passive_deletes=True,
        ),
    )

    __table_args__ = (
        db.CheckConstraint(
            "status IN "
            "('not_submitted', 'submitted', 'verified', 'rejected')",
            name="ck_guest_identities_status",
        ),
    )
