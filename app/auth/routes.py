from urllib.parse import urlsplit

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from . import bp
from .forms import LoginForm, RegisterForm, ForgotPasswordForm, ResetPasswordForm
from ..extensions import db, limiter
from ..models.user import ROLE_CUSTOMER, User
from ..services.audit import record

# Used so a wrong email takes about as long to reject as a wrong password.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def _safe_next(target):
    """Only allow redirects to paths on this same site."""
    if not target or not target.startswith("/"):
        return None
    if target.startswith("//") or "\\" in target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return None
    return target


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("20 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("auth.account"))
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(
            email=form.email.data.strip().lower(),
            full_name=form.full_name.data.strip(),
            phone=(form.phone.data or "").strip() or None,
            role=ROLE_CUSTOMER,  # always customer, never from the browser
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()
        record("register", user)
        db.session.commit()
        flash("Account created. Please log in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("auth.account"))
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = db.session.scalar(select(User).where(User.email == email))
        if user is None:
            check_password_hash(_DUMMY_HASH, form.password.data)
            ok = False
        else:
            ok = user.check_password(form.password.data) and user.active
        if not ok:
            record("login_failed", user, "email tried: " + email[:200])
            db.session.commit()
            flash("Invalid email or password.", "danger")
            return render_template("auth/login.html", form=form)
        login_user(user)
        record("login", user)
        db.session.commit()
        return redirect(_safe_next(request.args.get("next")) or url_for("auth.account"))
    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    record("logout", current_user)
    db.session.commit()
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("public.home"))


@bp.route("/account")
@login_required
def account():
    from ..models.hotel import Reservation
    from ..models.guest_payment import GuestPayment

    if current_user.role != ROLE_CUSTOMER:
        return redirect(url_for("admin.dashboard"))

    bookings = db.session.scalars(
        select(Reservation)
        .where(Reservation.user_id == current_user.id)
        .order_by(
            Reservation.check_in_date.desc(),
            Reservation.id.desc()
        )
    ).all()

    booking_ids = [booking.id for booking in bookings]

    payments = []
    if booking_ids:
        payments = db.session.scalars(
            select(GuestPayment)
            .where(GuestPayment.reservation_id.in_(booking_ids))
            .order_by(GuestPayment.id.desc())
        ).all()

    booking_references = {
        booking.id: booking.reference
        for booking in bookings
    }

    return render_template(
        "auth/account.html",
        bookings=bookings,
        payments=payments,
        booking_references=booking_references,
    )


@bp.route('/staff-login', methods=['GET', 'POST'])
@limiter.limit('10 per minute', methods=['POST'])
def staff_login():
    if current_user.is_authenticated:
        if current_user.is_staff:
            return redirect(url_for('admin.dashboard'))
        return redirect(url_for('auth.account'))
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = db.session.scalar(select(User).where(User.email == email))
        ok = user is not None and user.active and user.is_staff and user.check_password(form.password.data)
        if not ok:
            if user is None:
                check_password_hash(_DUMMY_HASH, form.password.data)
            record('staff_login_failed', user, 'staff login attempt')
            db.session.commit()
            flash('Invalid staff credentials.', 'danger')
        else:
            login_user(user)
            record('staff_login', user)
            db.session.commit()
            return redirect(url_for('admin.dashboard'))
    return render_template('auth/staff_login.html', form=form)


@bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def forgot_password():
    from ..services.customer_email import make_reset_token, send_password_reset
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = db.session.scalar(select(User).where(User.email == email))
        if user is not None and user.active and user.role == ROLE_CUSTOMER:
            token = make_reset_token(user)
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            send_password_reset(user.email, reset_url)
        flash("If a customer account exists for that email, a reset link will be sent.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot_password.html", form=form)


@bp.route("/reset-password/<token>", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def reset_password(token):
    from ..services.customer_email import verify_reset_token
    user = verify_reset_token(token)
    if user is None:
        flash("This reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))
    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        db.session.commit()
        flash("Password updated. Please log in.", "success")
        return redirect(url_for("auth.login"))
    response = render_template("auth/reset_password.html", form=form)
    return response, 200, {"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}
