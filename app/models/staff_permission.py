from ..extensions import db


class StaffPermission(db.Model):
    __tablename__ = "staff_permissions"
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    permission = db.Column(db.String(64), primary_key=True)
    allowed = db.Column(db.Boolean, nullable=False)
