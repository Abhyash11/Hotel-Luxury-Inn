from flask import jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import text

from . import bp
from ..currency import SUPPORTED_CURRENCIES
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


@bp.route("/currency", methods=["POST"])
def set_currency():
    currency = request.form.get("currency", "").upper()

    if currency not in SUPPORTED_CURRENCIES:
        return "Unsupported currency", 400

    session["display_currency"] = currency
    return redirect(url_for("public.home"))
