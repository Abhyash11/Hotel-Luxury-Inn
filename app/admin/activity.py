"""Staff-only activity history (no customer access)."""
from flask import render_template, request
from sqlalchemy import select
from . import bp
from ..auth.decorators import roles_required
from ..extensions import db
from ..models.audit import AuditLog
from ..models.user import ROLE_ADMIN, ROLE_MANAGER, User

@bp.route("/activity")
@roles_required(ROLE_ADMIN, ROLE_MANAGER)
def activity_history():
    page = request.args.get("page", 1, type=int)
    page = max(1, min(page, 100000))
    entries = db.paginate(
        select(AuditLog, User.full_name).outerjoin(User, AuditLog.user_id == User.id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()),
        page=page, per_page=30, error_out=False
    )
    return render_template("admin/activity.html", entries=entries)
