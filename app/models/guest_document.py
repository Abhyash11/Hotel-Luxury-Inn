"""Private guest identity document metadata."""

from ..extensions import db
from .base import TimestampMixin


class GuestDocument(TimestampMixin, db.Model):
    __tablename__ = "guest_documents"

    id = db.Column(db.Integer, primary_key=True)

    identity_id = db.Column(
        db.Integer,
        db.ForeignKey("guest_identities.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    storage_key = db.Column(
        db.String(100),
        nullable=False,
        unique=True,
    )

    content_type = db.Column(
        db.String(50),
        nullable=False,
    )

    size_bytes = db.Column(
        db.Integer,
        nullable=False,
    )

    identity = db.relationship(
        "GuestIdentity",
        backref=db.backref(
            "document",
            uselist=False,
            cascade="all, delete-orphan",
        ),
    )

    __table_args__ = (
        db.CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 5242880",
            name="ck_guest_document_size",
        ),
    )
