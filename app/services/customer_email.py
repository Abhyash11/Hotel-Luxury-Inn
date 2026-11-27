"""Optional SMTP mailer and short-lived, single-use customer password reset tokens."""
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
    return _send(email, "Reset your Hotel Luxury Inn password", "Use this link within 15 minutes to reset your password:\n\n" + reset_url + "\n\nIf you did not request this, ignore this email.")


def send_booking_confirmation(reservation):
    if not reservation.guest_email or reservation.guest_email.endswith("@invalid.example"):
        return False
    body = ("Your booking is confirmed.\n\n"
            "Booking reference: " + reservation.reference + "\n"
            "Check-in: " + str(reservation.check_in_date) + "\n"
            "Check-out: " + str(reservation.check_out_date) + "\n"
            "Total (NPR): " + format(reservation.total_cents / 100, ".2f") + "\n")
    return _send(reservation.guest_email, "Booking confirmed - " + reservation.reference, body)
