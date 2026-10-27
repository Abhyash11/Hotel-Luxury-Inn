"""Staff-only walk-in registration."""
from datetime import date, timedelta
from flask import flash, redirect, render_template, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import DateField, IntegerField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional
from sqlalchemy import select
from . import bp
from ..auth.decorators import roles_required
from ..extensions import db
from ..models.hotel import Room
from ..services.hotel import BookingError
from ..services.walkins import register_walkin

FRONT_DESK = ("admin", "manager", "receptionist")


class WalkInForm(FlaskForm):
    room_id = SelectField("Room number", coerce=int, validators=[InputRequired()])
    check_in = DateField("Check-in", validators=[DataRequired()])
    check_out = DateField("Check-out", validators=[DataRequired()])
    adults = IntegerField("Adults", validators=[InputRequired(), NumberRange(min=1, max=20)])
    children = IntegerField("Children", validators=[InputRequired(), NumberRange(min=0, max=20)])
    guest_name = StringField("Guest name", validators=[DataRequired(), Length(max=120)])
    guest_email = StringField("Email (optional)", validators=[Optional(), Length(max=254)])
    guest_phone = StringField("Phone", validators=[Optional(), Length(max=30)])
    submit = SubmitField("Register and check in")


@bp.route("/hotel/walk-in", methods=["GET", "POST"])
@roles_required(*FRONT_DESK)
def hotel_walkin():
    form = WalkInForm()
    rooms = db.session.scalars(
        select(Room).where(Room.active.is_(True),
                           Room.housekeeping_status.in_(("clean", "inspected")))
        .order_by(Room.room_number)
    ).all()
    form.room_id.choices = [(r.id, "Room " + r.room_number + " ??? " + r.room_type.name) for r in rooms if r.room_type.active]
    if not form.is_submitted():
        form.check_in.data = date.today()
        form.check_out.data = date.today() + timedelta(days=1)
        form.adults.data = 1
        form.children.data = 0
    if form.validate_on_submit():
        try:
            reservation = register_walkin(
                room_id=form.room_id.data, check_in=form.check_in.data,
                check_out=form.check_out.data, adults=form.adults.data,
                children=form.children.data, guest_name=form.guest_name.data,
                guest_email=form.guest_email.data, guest_phone=form.guest_phone.data,
                staff=current_user._get_current_object(),
            )
            flash("Walk-in guest checked in: " + reservation.reference, "success")
            return redirect(url_for("admin.staff_reservations"))
        except BookingError as exc:
            flash(str(exc), "danger")
    return render_template("admin/hotel/walkin.html", form=form)
