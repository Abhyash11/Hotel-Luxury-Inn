"""Permission-controlled guest identity verification."""

from ..extensions import db
from ..models.guest_identity import GuestIdentity
from .audit import record
from .permissions import allowed


class IdentityVerificationError(ValueError):
    """Raised when an identity verification action is invalid."""


def review_identity(identity, decision, user, commit=True):
    """Verify or reject a submitted identity.

    Only staff explicitly authorized for guest_identity_verify may act.
    The caller may defer commit to combine this with other operations.
    """
    if user is None or not allowed(user, "guest_identity_verify"):
        raise PermissionError("Not authorized to verify guest identities.")

    if identity is None or not isinstance(identity, GuestIdentity):
        raise IdentityVerificationError("Guest identity record not found.")

    if decision not in ("verified", "rejected"):
        raise IdentityVerificationError("Invalid verification decision.")

    if identity.status != "submitted":
        raise IdentityVerificationError(
            "Only submitted identities can be verified or rejected."
        )

    identity.status = decision

    record(
        "guest_identity_" + decision,
        user=user,
        detail="identity_id=" + str(identity.id)
        + ";reservation_id=" + str(identity.reservation_id),
    )

    if commit:
        db.session.commit()

    return identity
