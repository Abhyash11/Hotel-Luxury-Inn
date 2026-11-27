$ErrorActionPreference = 'Stop'
if (-not (Test-Path 'app/services/hotel.py')) { throw 'Run from hotel_restaurant root' }
@'
from pathlib import Path
import ast
from datetime import datetime
import shutil

root = Path.cwd()
checks = ['app/services/hotel.py','app/admin/__init__.py','app/admin/hotel.py','app/models/hotel.py','app/admin/forms.py','app/templates/admin/hotel/reservations.html']
for f in checks:
    if not (root/f).is_file(): raise SystemExit('Missing '+f)
service = (root/'app/services/hotel.py').read_text(encoding='utf-8-sig')
admin = (root/'app/admin/hotel.py').read_text(encoding='utf-8-sig')
models = (root/'app/models/hotel.py').read_text(encoding='utf-8-sig')
assert 'def validate_dates(' in service and 'def validate_party(' in service and 'def price_stay(' in service
assert 'def change_status(' in service and 'def new_reference(' in service and 'def nights_between(' in service
assert 'def available_rooms(' in service and 'def release_expired_holds(' in service
assert 'FRONT_DESK' in admin and 'def _me(' in admin
assert 'class Reservation(' in models and 'class RoomNight(' in models
assert 'guest_email = db.Column(db.String(254), nullable=False)' in models
assert 'db.UniqueConstraint("room_id", "night"' in models
assert 'from . import photos' in (root/'app/admin/__init__.py').read_text(encoding='utf-8-sig')
assert not (root/'app/admin/walkins.py').exists(), 'walkins.py already exists; stopping to avoid overwrite'
assert not (root/'app/services/walkins.py').exists(), 'walkins service already exists; stopping to avoid overwrite'
assert not (root/'app/templates/admin/hotel/walkin.html').exists(), 'walkin template already exists'
assert not (root/'tests/test_walkins.py').exists(), 'walkin tests already exist'
backup = root/'backups'/('phase8b_install_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for f in ['app/admin/__init__.py','app/templates/admin/hotel/reservations.html']:
    dest=backup/f; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(root/f,dest)
print('Preflight OK. Backup:',backup)

(root/'app/services/walkins.py').write_text('''"""Walk-in reservations: use the existing hotel calendar and status rules."""
from datetime import date
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models.hotel import Reservation, Room, RoomNight
from .hotel import (BookingError, available_rooms, change_status, new_reference,
                    nights_between, price_stay, release_expired_holds,
                    validate_dates, validate_party)


def register_walkin(*, room_id, check_in, check_out, adults, children,
                    guest_name, guest_email, guest_phone, staff):
    if check_in != date.today():
        raise BookingError("Walk-in check-in must start today.")
    validate_dates(check_in, check_out)
    guest_name = (guest_name or "").strip()
    guest_email = (guest_email or "").strip().lower()
    guest_phone = (guest_phone or "").strip()
    if not guest_name or len(guest_name) > 120:
        raise BookingError("Enter a guest name (maximum 120 characters).")
    if len(guest_email) > 254 or (guest_email and ("@" not in guest_email or " " in guest_email)):
        raise BookingError("Enter a valid email address or leave it blank.")
    if len(guest_phone) > 30:
        raise BookingError("Phone number is too long.")
    if not guest_email and not guest_phone:
        raise BookingError("Enter a phone number if the guest has no email.")
    if not isinstance(room_id, int) or not isinstance(adults, int) or not isinstance(children, int):
        raise BookingError("Invalid room or guest count.")
    for attempt in range(3):
        try:
            release_expired_holds()
            room = db.session.get(Room, room_id)
            if room is None or not room.active or not room.room_type.active:
                raise BookingError("This room is not available.")
            if room.housekeeping_status not in ("clean", "inspected"):
                raise BookingError("Choose a clean or inspected room.")
            validate_party(room.room_type, adults, children)
            if room.id not in [r.id for r in available_rooms(room.room_type_id, check_in, check_out)]:
                raise BookingError("This room is already booked or blocked for those dates.")
            rates = price_stay(room.room_type, check_in, check_out)
            reservation = Reservation(
                reference=new_reference(), user_id=None, room_type_id=room.room_type_id,
                room_id=room.id, check_in_date=check_in, check_out_date=check_out,
                adults=adults, children=children, guest_name=guest_name,
                guest_email=guest_email or "walkin-no-email@invalid.example",
                guest_phone=guest_phone or None, status="confirmed",
                total_cents=sum(rates), expires_at=None,
            )
            db.session.add(reservation)
            db.session.flush()
            db.session.add_all([
                RoomNight(room_id=room.id, night=night, reservation_id=reservation.id, rate_cents=rate)
                for night, rate in zip(nights_between(check_in, check_out), rates)
            ])
            db.session.flush()  # enforce unique room/night before changing status
            change_status(reservation, "checked_in", staff, commit=False)
            db.session.commit()
            return reservation
        except IntegrityError:
            db.session.rollback()
            if attempt == 2:
                raise BookingError("Room availability changed. Please try again.")
        except Exception:
            db.session.rollback()
            raise
    raise BookingError("Unable to register the walk-in guest.")
''',encoding='utf-8')

(root/'app/admin/walkins.py').write_text('''"""Staff-only walk-in registration."""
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
    form.room_id.choices = [(r.id, "Room " + r.room_number + " — " + r.room_type.name) for r in rooms if r.room_type.active]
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
''',encoding='utf-8')

(root/'app/templates/admin/hotel/walkin.html').write_text('''{% extends "base.html" %}
{% block title %}Walk-in Check-in | Hotel Luxury Inn{% endblock %}
{% block content %}
<div class="container py-4" style="max-width:760px">
  <p class="text-uppercase small text-muted">Hotel Luxury Inn · Front Desk</p>
  <h1>Register a walk-in guest</h1>
  <p class="text-muted">Select a clean room. Check-in starts today; the system checks room availability again when you submit.</p>
  <form method="post" class="card p-4 shadow-sm">
    {{ form.hidden_tag() }}
    {% for field in [form.room_id, form.check_in, form.check_out, form.adults, form.children, form.guest_name, form.guest_phone, form.guest_email] %}
      <div class="mb-3">
        {{ field.label(class="form-label fw-semibold") }}
        {{ field(class="form-control" if field.name != "room_id" else "form-select") }}
        {% for error in field.errors %}<div class="text-danger small">{{ error }}</div>{% endfor %}
      </div>
    {% endfor %}
    <p class="small text-muted">If no email is provided, enter a phone number. Payment collection will be added separately.</p>
    {{ form.submit(class="btn btn-primary") }}
  </form>
  <a class="d-inline-block mt-3" href="{{ url_for('admin.staff_reservations') }}">Back to front desk</a>
</div>
{% endblock %}
''',encoding='utf-8')

init_path=root/'app/admin/__init__.py'
init=init_path.read_text(encoding='utf-8-sig')
init += '\nfrom . import walkins  # noqa: E402,F401\n'
init_path.write_text(init,encoding='utf-8')
res_path=root/'app/templates/admin/hotel/reservations.html'
res=res_path.read_text(encoding='utf-8-sig')
needle='<h1>Front Desk Reservations</h1>'
if res.count(needle)!=1: raise SystemExit('Unexpected reservations template; restore backup and stop')
res=res.replace(needle,needle+'\n<p><a class="btn btn-primary" href="{{ url_for(\'admin.hotel_walkin\') }}">Register walk-in guest</a></p>')
res_path.write_text(res,encoding='utf-8')
print('Phase 8B walk-in code installed. No migrations or database writes performed.')
'@ | python -
if ($LASTEXITCODE -ne 0) { throw 'Installation failed. Do not run further commands.' }
python -m compileall -q app
if ($LASTEXITCODE -ne 0) { throw 'Compile failed' }
python -m pytest -q --tb=short
if ($LASTEXITCODE -ne 0) { throw 'Tests failed; share output before continuing' }
Write-Host 'Install checks completed. Review the output above.'
