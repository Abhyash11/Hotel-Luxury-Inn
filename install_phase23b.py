from pathlib import Path
from datetime import datetime
import ast, py_compile, shutil, sys

root=Path.cwd()
files={
 'routes':root/'app/auth/routes.py',
 'forms':root/'app/auth/forms.py',
 'login':root/'app/templates/auth/login.html',
 'hotel':root/'app/services/hotel.py',
 'config':root/'app/config.py',
 'mail':root/'app/services/customer_email.py',
 'forgot':root/'app/templates/auth/forgot_password.html',
 'reset':root/'app/templates/auth/reset_password.html',
 'tests':root/'tests/test_phase23b_customer_email.py',
}
for k in ('routes','forms','login','hotel','config'):
 if not files[k].exists(): sys.exit('STOP: Missing '+str(files[k]))
original={k:p.read_text(encoding='utf-8') for k,p in files.items() if p.exists()}
if 'def forgot_password(' in original['routes'] or 'def send_booking_confirmation(' in original['hotel']:
 sys.exit('STOP: Phase 23B appears already installed; no changes made.')

def replace_once(text,old,new,name):
 if text.count(old)!=1: raise ValueError('STOP: Expected exact insertion point in '+name+' (found '+str(text.count(old))+'). No changes made.')
 return text.replace(old,new,1)

forms=original['forms']+'''

class ForgotPasswordForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=254)])
    submit = SubmitField("Send reset link")


class ResetPasswordForm(FlaskForm):
    password = PasswordField("New password", validators=[DataRequired(), Length(min=10, max=128)])
    confirm = PasswordField("Confirm password", validators=[DataRequired(), EqualTo("password")])
    submit = SubmitField("Reset password")
'''
routes=replace_once(original['routes'],'from .forms import LoginForm, RegisterForm','from .forms import LoginForm, RegisterForm, ForgotPasswordForm, ResetPasswordForm','routes imports')
routes += '''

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
'''
login=original["login"]
if login.count("{% endblock %}") < 1:
    raise SystemExit("STOP: Login template has no endblock.")
if "auth.forgot_password" in login:
    raise SystemExit("STOP: Forgot Password link already exists.")
login=login.rsplit("{% endblock %}", 1)[0] + '''<p class="mt-2"><a href="{{ url_for('auth.forgot_password') }}">Forgot password?</a></p>
{% endblock %}'''

config=replace_once(original['config'],'    DEBUG = False\n    TESTING = False','''    DEBUG = False
    TESTING = False
    SMTP_HOST = os.environ.get("SMTP_HOST", "")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USERNAME = os.environ.get("SMTP_USERNAME", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    SMTP_FROM = os.environ.get("SMTP_FROM", "")
    SMTP_USE_TLS = os.environ.get("SMTP_USE_TLS", "true").lower() == "true"''','config')

# Send only on committed status changes. Call in both create and change paths.
hotel=original['hotel']
hotel=replace_once(hotel,'            db.session.commit()\n            return reservation','''            db.session.commit()
            if status == "confirmed":
                from .customer_email import send_booking_confirmation
                send_booking_confirmation(reservation)
            return reservation''','hotel create')
hotel=replace_once(hotel,'    if commit:\n        db.session.commit()\n    return reservation','''    if commit:
        db.session.commit()
        if new_status == "confirmed":
            from .customer_email import send_booking_confirmation
            send_booking_confirmation(reservation)
    return reservation''','hotel change')

mail='''"""Optional SMTP mailer and short-lived, single-use customer password reset tokens."""
import hashlib
import logging
import smtplib
import ssl
from email.message import EmailMessage
from flask import current_app
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from ..extensions import db
from ..models.user import User, ROLE_CUSTOMER

logger = logging.getLogger(__name__)


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="customer-password-reset-v1")


def _fingerprint(user):
    return hashlib.sha256(user.password_hash.encode("utf-8")).hexdigest()[:24]


def make_reset_token(user):
    return _serializer().dumps({"uid": user.id, "fp": _fingerprint(user)})


def verify_reset_token(token):
    try:
        payload = _serializer().loads(token, max_age=900)
        user_id = payload.get("uid")
        if type(user_id) is not int:
            return None
        user = db.session.get(User, user_id)
        if user and user.active and user.role == ROLE_CUSTOMER and payload.get("fp") == _fingerprint(user):
            return user
    except (BadSignature, SignatureExpired, AttributeError, TypeError, ValueError):
        pass
    return None


def _send(to, subject, body):
    config = current_app.config
    host = config.get("SMTP_HOST", "")
    sender = config.get("SMTP_FROM", "")
    if not host or not sender:
        logger.warning("Customer email not sent: SMTP_HOST or SMTP_FROM not configured")
        return False
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(host, config.get("SMTP_PORT", 587), timeout=10) as smtp:
            smtp.ehlo()
            if config.get("SMTP_USE_TLS", True):
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
            username = config.get("SMTP_USERNAME", "")
            if username:
                smtp.login(username, config.get("SMTP_PASSWORD", ""))
            smtp.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException):
        logger.exception("Customer email delivery failed")
        return False


def send_password_reset(email, reset_url):
    return _send(email, "Reset your Hotel Luxury Inn password", "Use this link within 15 minutes to reset your password:\\n\\n" + reset_url + "\\n\\nIf you did not request this, ignore this email.")


def send_booking_confirmation(reservation):
    if not reservation.guest_email or reservation.guest_email.endswith("@invalid.example"):
        return False
    body = ("Your booking is confirmed.\\n\\n"
            "Booking reference: " + reservation.reference + "\\n"
            "Check-in: " + str(reservation.check_in_date) + "\\n"
            "Check-out: " + str(reservation.check_out_date) + "\\n"
            "Total (NPR): " + format(reservation.total_cents / 100, ".2f") + "\\n")
    return _send(reservation.guest_email, "Booking confirmed - " + reservation.reference, body)
'''
forgot='''{% extends "base.html" %}
{% from "_macros.html" import render_field %}
{% block title %}Forgot password - {{ business_name }}{% endblock %}
{% block content %}
<div class="row justify-content-center"><div class="col-md-6 col-lg-5">
<h1 class="h3 mb-3">Forgot password</h1>
<p>Enter your customer account email address. If an account exists, we will send a reset link.</p>
<form method="post" novalidate>{{ form.hidden_tag() }}{{ render_field(form.email) }}{{ form.submit(class="btn btn-dark w-100") }}</form>
</div></div>
{% endblock %}
'''
reset='''{% extends "base.html" %}
{% from "_macros.html" import render_field %}
{% block title %}Reset password - {{ business_name }}{% endblock %}
{% block content %}
<div class="row justify-content-center"><div class="col-md-6 col-lg-5">
<h1 class="h3 mb-3">Reset password</h1>
<form method="post" novalidate>{{ form.hidden_tag() }}{{ render_field(form.password) }}{{ render_field(form.confirm) }}{{ form.submit(class="btn btn-dark w-100") }}</form>
</div></div>
{% endblock %}
'''
tests='''from app import create_app
from app.extensions import db
from app.models.user import User, ROLE_CUSTOMER
from app.services.customer_email import make_reset_token, verify_reset_token


def test_reset_token_single_use_and_invalidated_by_password_change():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        try:
            user = User(email="phase23b@example.com", full_name="Customer", role=ROLE_CUSTOMER)
            user.set_password("initial-password-123")
            db.session.add(user)
            db.session.commit()
            token = make_reset_token(user)
            assert verify_reset_token(token).id == user.id
            user.set_password("changed-password-123")
            db.session.commit()
            assert verify_reset_token(token) is None
            assert verify_reset_token("bad-token") is None
        finally:
            db.session.remove()
            db.drop_all()


def test_forgot_password_page_available():
    app = create_app("testing")
    with app.test_client() as client:
        response = client.get("/auth/forgot-password")
        assert response.status_code == 200
        assert b"Forgot password" in response.data
'''
new={'routes':routes,'forms':forms,'login':login,'hotel':hotel,'config':config,'mail':mail,'forgot':forgot,'reset':reset,'tests':tests}
for k in ('routes','forms','hotel','config','mail','tests'):
 ast.parse(new[k],filename=str(files[k]))
for k in ('mail','forgot','reset','tests'):
 if files[k].exists(): raise SystemExit('STOP: File already exists, refusing to overwrite: '+str(files[k]))
stamp=datetime.now().strftime('%Y%m%d_%H%M%S')
for k in ('routes','forms','login','hotel','config'):
 p=files[k]; backup=p.with_name(p.name+'.phase23b_'+stamp+'.bak'); shutil.copy2(p,backup); print('Backup:',backup)
for k,value in new.items():
 p=files[k];p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value,encoding='utf-8');print('Installed:',p)
print('Phase 23B installed locally. Run: python -m pytest -q')
print('SMTP email will NOT send until SMTP_HOST, SMTP_FROM and optional SMTP credentials are configured.')

