from flask import Blueprint

bp = Blueprint("admin", __name__, url_prefix="/admin")

from . import hotel, restaurant, routes  # noqa: E402,F401

from . import restaurant_billing  # noqa: E402,F401
from . import photos  # noqa: E402,F401

from . import walkins  # noqa: E402,F401

from . import guest_account  # noqa: E402,F401

from . import staff  # noqa: E402,F401

from . import activity  # noqa: E402,F401

from . import guest_identity  # noqa: E402,F401

from . import finance  # noqa: E402,F401
