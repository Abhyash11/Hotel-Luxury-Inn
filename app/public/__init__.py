from flask import Blueprint

bp = Blueprint("public", __name__)

from . import routes  # noqa: E402,F401
# from . import guest_documents  # Disabled until security review
