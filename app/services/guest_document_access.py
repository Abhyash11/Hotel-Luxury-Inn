"""Signed access tokens for guest document submission."""

from flask import current_app
from itsdangerous import (
    URLSafeTimedSerializer,
    BadSignature,
    SignatureExpired,
)


TOKEN_SALT = "hotel-guest-document-upload-v1"
TOKEN_MAX_AGE = 24 * 60 * 60


def _serializer():
    return URLSafeTimedSerializer(
        current_app.config["SECRET_KEY"],
        salt=TOKEN_SALT,
    )


def create_document_token(reservation_id):
    """Create a signed, time-limited reservation access token."""
    if not isinstance(reservation_id, int) or isinstance(reservation_id, bool) or reservation_id <= 0:
        raise ValueError("Invalid reservation ID.")

    return _serializer().dumps(
        {"reservation_id": reservation_id}
    )


def verify_document_token(token):
    """Return the reservation ID if the token is valid."""
    if not isinstance(token, str) or not token:
        return None

    try:
        data = _serializer().loads(
            token,
            max_age=TOKEN_MAX_AGE,
        )
    except (BadSignature, SignatureExpired):
        return None

    if not isinstance(data, dict):
        return None

    reservation_id = data.get("reservation_id")

    if (
        not isinstance(reservation_id, int)
        or isinstance(reservation_id, bool)
        or reservation_id <= 0
    ):
        return None

    return reservation_id
