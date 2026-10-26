from flask import render_template

from . import bp
from ..auth.decorators import roles_required
from ..models.user import STAFF_ROLES


@bp.route("/")
@roles_required(*STAFF_ROLES)
def dashboard():
    return render_template("admin/dashboard.html")
