from ..extensions import db
from .base import TimestampMixin


class HotelPhoto(TimestampMixin, db.Model):
    __tablename__ = "hotel_photos"

    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(100), unique=True, nullable=False)
    caption = db.Column(db.String(160))
    room_type_id = db.Column(
        db.Integer,
        db.ForeignKey("room_types.id"),
        nullable=True,
        index=True,
    )
    is_homepage = db.Column(db.Boolean, nullable=False, default=False)
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    room_type = db.relationship("RoomType")
