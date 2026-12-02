"""Portfolio 2 - runs the real validation code for the 6 test logs.

Put this file in the tests/ folder and run:
    python -m pytest tests/test_portfolio2_validation.py -s -v

Each test prints one line: LOG | ROW | TEST DATA | ACTUAL RESULT | MATCH/MISMATCH
Copy the ACTUAL RESULT into the Actual Result column of the Word document.
MISMATCH means the code did something different from the Expected Result.
Cases that only exist in the web form (text like "abc" in a date box, empty
date, adults typed as text) are NOT here - test those in the browser.
"""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.extensions import db
from app.models.hotel import Room, RoomType
from app.services.hotel import BookingError, validate_dates, validate_party
from app.services.walkins import register_walkin

TODAY = date.today()
DAY = timedelta(days=1)


def outcome(fn):
    try:
        fn()
        return "Accepted"
    except BookingError as exc:
        return "Rejected: " + str(exc)


def report(log, row, data, actual, expected):
    ok = actual.startswith("Accepted") if expected == "accept" else actual.startswith("Rejected")
    shown = data if len(data) <= 38 else data[:35] + "..."
    print(f"\n{log:9} | {row:14} | {shown:38} | {actual} | {'MATCH' if ok else 'MISMATCH'}")
    assert ok, f"{log} {row}: expected {expected}, got {actual}"


# ---------------------------------------------------------------- walk-in helpers
@pytest.fixture()
def desk(app, make_user):
    room_type = RoomType(name="Double", base_rate_cents=9000, max_adults=2, max_guests=2)
    db.session.add(room_type)
    db.session.flush()
    room = Room(room_number="101", room_type_id=room_type.id, housekeeping_status="clean")
    db.session.add(room)
    db.session.commit()
    staff = make_user(email="staff@hotelguest.com", full_name="Front Desk")
    return app, room.id, staff


def walkin(desk, name="Test Guest", email="customer@example.com", phone="07123456789"):
    app, room_id, staff = desk
    with app.test_request_context():
        return outcome(lambda: register_walkin(
            room_id=room_id, check_in=TODAY, check_out=TODAY + DAY,
            adults=1, children=0, guest_name=name, guest_email=email,
            guest_phone=phone, staff=staff))


# ---------------------------------------------------------------- LOG 1: guest_name
NAME_CASES = [
    ("Extreme Min", "", "reject"),
    ("Min -1", "   ", "reject"),
    ("Min", "A", "accept"),
    ("Min +1", "Al", "accept"),
    ("Max -1", "A" * 119, "accept"),
    ("Max", "A" * 120, "accept"),
    ("Max +1", "A" * 121, "reject"),
    ("Mid", "Abyash Poudel", "accept"),
    ("Extreme Max", "A" * 1000, "reject"),
    ("Invalid type", "12345", "accept"),
    ("Other 1", "O'Brien-Smith", "accept"),
    ("Other 2", "Robert'); DROP TABLE reservations;--", "accept"),
]


@pytest.mark.parametrize("row,value,expected", NAME_CASES)
def test_log1_guest_name(desk, row, value, expected):
    report("LOG1 name", row, repr(value), walkin(desk, name=value), expected)


# ---------------------------------------------------------------- LOG 2: guest_email
EMAIL_CASES = [
    ("Extreme Min", "", "accept"),
    ("Min -1", "a", "reject"),
    ("Min", "a@b", "accept"),
    ("Min +1", "a@b.c", "accept"),
    ("Max -1", "a" * 249 + "@b.c", "accept"),
    ("Max", "a" * 250 + "@b.c", "accept"),
    ("Max +1", "a" * 251 + "@b.c", "reject"),
    ("Mid", "customer@example.com", "accept"),
    ("Extreme Max", "a" * 1000 + "@example.com", "reject"),
    ("Invalid type", "john smith@mail.com", "reject"),
    ("Other 2", "john@@mail.com", "accept"),
]


@pytest.mark.parametrize("row,value,expected", EMAIL_CASES)
def test_log2_guest_email(desk, row, value, expected):
    report("LOG2 email", row, repr(value), walkin(desk, email=value), expected)


def test_log2_email_and_phone_both_empty(desk):
    report("LOG2 email", "Other 1", "email '' and phone ''",
           walkin(desk, email="", phone=""), "reject")


# ---------------------------------------------------------------- LOG 3: guest_phone
PHONE_CASES = [
    ("Extreme Min", "", "accept"),
    ("Min", "1", "accept"),
    ("Min +1", "12", "accept"),
    ("Max -1", "1" * 29, "accept"),
    ("Max", "1" * 30, "accept"),
    ("Max +1", "1" * 31, "reject"),
    ("Mid", "07123456789", "accept"),
    ("Extreme Max", "1" * 100, "reject"),
    ("Invalid type", "abcdefghij", "accept"),
    ("Other 1", "+4512345678", "accept"),
]


@pytest.mark.parametrize("row,value,expected", PHONE_CASES)
def test_log3_guest_phone(desk, row, value, expected):
    report("LOG3 phone", row, repr(value), walkin(desk, phone=value), expected)


def test_log3_phone_and_email_both_empty(desk):
    report("LOG3 phone", "Other 2", "phone '' and email ''",
           walkin(desk, email="", phone=""), "reject")


# ---------------------------------------------------------------- LOG 4: check_in_date
CHECKIN_CASES = [
    ("Extreme Min", date(1900, 1, 1), "reject"),
    ("Min -1", TODAY - DAY, "reject"),
    ("Min", TODAY, "accept"),
    ("Min +1", TODAY + DAY, "accept"),
    ("Mid", TODAY + 30 * DAY, "accept"),
    ("Extreme Max", date(2100, 1, 1), "accept"),
]


@pytest.mark.parametrize("row,check_in,expected", CHECKIN_CASES)
def test_log4_check_in(row, check_in, expected):
    actual = outcome(lambda: validate_dates(check_in, check_in + DAY))
    report("LOG4 in", row, str(check_in), actual, expected)


# ---------------------------------------------------------------- LOG 5: check_out_date
CHECK_IN = TODAY + 7 * DAY
CHECKOUT_CASES = [
    ("Extreme Min", date(1900, 1, 1), "reject"),
    ("Min -1", CHECK_IN, "reject"),
    ("Min", CHECK_IN + 1 * DAY, "accept"),
    ("Min +1", CHECK_IN + 2 * DAY, "accept"),
    ("Max -1", CHECK_IN + 29 * DAY, "accept"),
    ("Max", CHECK_IN + 30 * DAY, "accept"),
    ("Max +1", CHECK_IN + 31 * DAY, "reject"),
    ("Mid", CHECK_IN + 7 * DAY, "accept"),
    ("Extreme Max", date(9999, 12, 31), "reject"),
    ("Other 1", CHECK_IN - DAY, "reject"),
]


@pytest.mark.parametrize("row,check_out,expected", CHECKOUT_CASES)
def test_log5_check_out(row, check_out, expected):
    actual = outcome(lambda: validate_dates(CHECK_IN, check_out))
    report("LOG5 out", row, f"in {CHECK_IN} out {check_out}", actual, expected)


# ---------------------------------------------------------------- LOG 6: adults
ROOM_TYPE = SimpleNamespace(active=True, max_adults=2, max_guests=2)
ADULT_CASES = [
    ("Extreme Min", -1, 0, "reject"),
    ("Min -1", 0, 0, "reject"),
    ("Min", 1, 0, "accept"),
    ("Max", 2, 0, "accept"),
    ("Max +1", 3, 0, "reject"),
    ("Extreme Max", 1000, 0, "reject"),
    ("Other 1", 2, 1, "reject"),
    ("Other 2", 1, -1, "reject"),
]


@pytest.mark.parametrize("row,adults,children,expected", ADULT_CASES)
def test_log6_adults(row, adults, children, expected):
    actual = outcome(lambda: validate_party(ROOM_TYPE, adults, children))
    report("LOG6 adults", row, f"adults {adults}, children {children}", actual, expected)
