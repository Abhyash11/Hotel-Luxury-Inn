"""Customer identity document submission.

Development feature: do not use with real identity documents until
security, retention, and access-control reviews are completed.
"""

import os
import secrets
from pathlib import Path

from flask import (
    abort, current_app, flash, redirect,
    render_template, request, url_for,
)
from sqlalchemy import select

from . import bp
from ..extensions import db
from ..models.hotel import Reservation
from ..models.guest_identity import GuestIdentity
from ..models.guest_document import GuestDocument
from ..services.guest_document_access import verify_document_token


MAX_DOCUMENT_BYTES = 5 * 1024 * 1024

ALLOWED_TYPES = {
    "passport",
    "national_id",
    "citizenship",
}


def detect_file_type(data):
    """Check file signatures, not just extensions."""
    if data.startswith(bytes.fromhex("ffd8ff")) and data.endswith(
        bytes.fromhex("ffd9")
    ):
        return "image/jpeg", ".jpg"

    if data.startswith(bytes.fromhex("89504e470d0a1a0a")):
        if b"IEND" in data[-32:]:
            return "image/png", ".png"

    if data.startswith(b"%PDF-") and b"%%EOF" in data[-2048:]:
        return "application/pdf", ".pdf"

    return None


def get_reservation(token):
    reservation_id = verify_document_token(token)

    if reservation_id is None:
        abort(404)

    reservation = db.session.get(Reservation, reservation_id)

    if reservation is None or reservation.status != "confirmed":
        abort(404)

    return reservation


@bp.get("/guest-documents/<token>")
def guest_document_form(token):
    get_reservation(token)

    return render_template(
        "public/guest_documents.html",
        token=token,
    )


@bp.post("/guest-documents/<token>/submit")
def submit_guest_document(token):
    reservation = get_reservation(token)

    name = request.form.get("full_name", "").strip()
    document_type = request.form.get("document_type", "").strip()
    uploaded = request.files.get("document")

    if not name or len(name) > 120:
        abort(400, "Enter a valid guest name.")

    if document_type not in ALLOWED_TYPES:
        abort(400, "Unsupported document type.")

    if uploaded is None or not uploaded.filename:
        abort(400, "Choose a document.")

    data = uploaded.stream.read(MAX_DOCUMENT_BYTES + 1)

    if not data or len(data) > MAX_DOCUMENT_BYTES:
        abort(400, "Document must be between 1 byte and 5 MB.")

    detected = detect_file_type(data)

    if detected is None:
        abort(400, "Unsupported or invalid document format.")

    content_type, extension = detected

    # For this initial version, allow one online submission
    # per reservation to avoid repeated document uploads.
    existing = db.session.scalar(
        select(GuestDocument.id)
        .join(GuestIdentity)
        .where(GuestIdentity.reservation_id == reservation.id)
        .limit(1)
    )

    if existing is not None:
        abort(409, "A document has already been submitted.")

    storage_dir = (
        Path(current_app.instance_path)
        / "private_guest_documents"
    )

    storage_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    storage_key = secrets.token_hex(24) + extension
    destination = storage_dir / storage_key

    identity = GuestIdentity(
        reservation_id=reservation.id,
        full_name=name,
        document_type=document_type,
        status="submitted",
    )

    try:
        # Exclusive creation prevents overwriting another file.
        with destination.open("xb") as output:
            output.write(data)

        try:
            os.chmod(destination, 0o600)
        except OSError:
            pass

        db.session.add(identity)
        db.session.flush()

        document = GuestDocument(
            identity_id=identity.id,
            storage_key=storage_key,
            content_type=content_type,
            size_bytes=len(data),
        )

        db.session.add(document)
        db.session.commit()

    except Exception:
        db.session.rollback()
        destination.unlink(missing_ok=True)
        raise

    flash(
        "Document submitted for staff review. "
        "Please bring your original ID to check-in.",
        "success",
    )

    return redirect(url_for("public.guest_document_success"))


@bp.get("/guest-documents/submitted")
def guest_document_success():
    return render_template(
        "public/guest_document_success.html"
    )
