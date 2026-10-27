from datetime import datetime, timezone
from app.admin.hotel import nepal_time
from app.models.hotel import Reservation

def test_nepal_time_conversion():
    assert nepal_time(datetime(2026, 10, 27, 0, 0, tzinfo=timezone.utc)) == "27 Oct 2026, 05:45:00 AM NPT"
    assert nepal_time(None) == "Not recorded"

def test_new_reservation_fields():
    assert hasattr(Reservation, "actual_check_in_at")
    assert hasattr(Reservation, "actual_check_out_at")
