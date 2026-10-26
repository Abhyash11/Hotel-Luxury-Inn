from flask import jsonify, render_template
from sqlalchemy import text

from . import bp
from ..extensions import db


@bp.route("/")
def home():
    return render_template("home.html")


@bp.route("/health")
def health():
    """Hosting services call this to check the app and database are alive."""
    try:
        db.session.execute(text("SELECT 1"))
    except Exception:
        return jsonify(status="error", database="unavailable"), 503
    return jsonify(status="ok", database="ok")
