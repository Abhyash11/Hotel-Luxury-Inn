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
