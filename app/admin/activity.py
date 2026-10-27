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
        select(AuditLog).order_by(
            AuditLog.created_at.desc(),
            AuditLog.id.desc()
        ),
        page=page,
        per_page=30,
        error_out=False,
    )

    staff_ids = {
        entry.user_id
        for entry in entries.items
        if entry.user_id is not None
    }

    staff_names = {}

    if staff_ids:
        staff_names = dict(
            db.session.execute(
                select(User.id, User.full_name).where(
                    User.id.in_(staff_ids)
                )
            ).all()
        )

    return render_template(
        "admin/activity.html",
        entries=entries,
        staff_names=staff_names,
    )
