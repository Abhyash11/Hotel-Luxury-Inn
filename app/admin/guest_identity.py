"""Staff-only guest identity verification pages."""

from flask import render_template
from flask_login import current_user

from . import bp
from ..auth.decorators import permission_required
from ..extensions import db
from ..models.hotel import Reservation
from ..services.permissions import allowed


@bp.route("/hotel/reservations/<int:reservation_id>/identities")
@permission_required("guest_identity_view")
def reservation_identities(reservation_id):
    """Show guest identities to authorized staff only."""
    reservation = db.get_or_404(Reservation, reservation_id)

    return render_template(
        "admin/hotel/guest_identities.html",
        reservation=reservation,
        identities=reservation.guest_identities,
        can_verify=allowed(
            current_user,
            "guest_identity_verify",
        ),
    )


@bp.route(
    "/hotel/reservations/<int:reservation_id>/identities/<int:identity_id>/<decision>",
    methods=["POST"],
)
@permission_required("guest_identity_verify")
def reservation_identity_decision(reservation_id, identity_id, decision):
    """Verify or reject a submitted guest identity."""
    from flask import abort, flash, redirect, url_for
    from ..models.guest_identity import GuestIdentity
    from ..services.guest_identity import (
        IdentityVerificationError,
        review_identity,
    )

    if decision not in ("verified", "rejected"):
        abort(404)

    identity = db.get_or_404(GuestIdentity, identity_id)

    if identity.reservation_id != reservation_id:
        abort(404)

    try:
        review_identity(
            identity,
            decision,
            current_user._get_current_object(),
        )
        flash("Guest identity " + decision + ".", "success")
    except IdentityVerificationError as error:
        db.session.rollback()
        flash(str(error), "danger")

    return redirect(
        url_for(
            "admin.reservation_identities",
            reservation_id=reservation_id,
        )
    )


@bp.route(
    "/hotel/reservations/<int:reservation_id>/identities/reception",
    methods=["POST"],
)
@permission_required("guest_identity_verify")
def submit_identity_at_reception(reservation_id):
    """Record an original ID presented to reception."""
    from flask import abort, flash, redirect, request, url_for
    from ..models.guest_identity import GuestIdentity
    from ..services.audit import record

    reservation = db.get_or_404(Reservation, reservation_id)

    if reservation.status not in ("confirmed", "checked_in"):
        abort(409)

    name = request.form.get("full_name", "").strip()
    document_type = request.form.get("document_type", "").strip()

    if not name or len(name) > 120:
        abort(400)

    if document_type not in (
        "passport", "national_id", "citizenship"
    ):
        abort(400)

    identity = GuestIdentity(
        reservation_id=reservation.id,
        full_name=name,
        document_type=document_type,
        status="submitted",
    )

    db.session.add(identity)
    db.session.flush()

    record(
        "guest_identity_submitted_at_reception",
        user=current_user._get_current_object(),
        detail=(
            "identity_id=" + str(identity.id)
            + ";reservation_id=" + str(reservation.id)
        ),
    )

    db.session.commit()

    flash(
        "ID recorded. Complete identity verification before check-in.",
        "success",
    )

    return redirect(
        url_for(
            "admin.reservation_identities",
            reservation_id=reservation.id,
        )
    )
