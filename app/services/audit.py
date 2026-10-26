from flask import has_request_context, request

from ..extensions import db
from ..models.audit import AuditLog


def record(action, user=None, detail=None):
    """Add an audit entry. The caller must commit the session.

    Never put passwords or tokens in `detail`.
    """
    ip = request.remote_addr if has_request_context() else None
    db.session.add(
        AuditLog(
            user_id=user.id if user is not None else None,
            action=action,
            detail=(detail or "")[:500],
            ip_address=ip,
        )
    )
