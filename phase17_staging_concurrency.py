from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier

from sqlalchemy import func, select

from app import create_app
from app.extensions import db
from app.models.hotel import Reservation, Room, RoomNight, RoomType
from app.services.hotel import BookingError, create_reservation

app = create_app("production")

with app.app_context():
    url = db.engine.url
    assert url.host == "localhost"
    assert url.port == 5432
    assert url.database == "hotel_luxury_inn_staging"
    assert url.username == "hotel_staging_user"

    room_type = RoomType(
        name="PHASE17_CONCURRENCY_TEST",
        base_rate_cents=500000,
        max_adults=2,
        max_guests=2,
        active=True,
    )
    db.session.add(room_type)
    db.session.flush()

    room = Room(
        room_number="T1701",
        room_type_id=room_type.id,
        active=True,
        housekeeping_status="clean",
    )
    db.session.add(room)
    db.session.commit()

    room_type_id = room_type.id
    room_id = room.id

check_in = date.today() + timedelta(days=60)
check_out = check_in + timedelta(days=2)

barrier = Barrier(2)

def attempt_booking(number):
    with app.app_context():
        try:
            room_type = db.session.get(RoomType, room_type_id)
            barrier.wait(timeout=15)

            reservation = create_reservation(
                room_type=room_type,
                check_in=check_in,
                check_out=check_out,
                adults=2,
                children=0,
                guest_name=f"Phase17 Test Guest {number}",
                guest_email=f"phase17-test-{number}@example.invalid",
                status="confirmed",
            )
            return ("SUCCESS", reservation.id)
        except BookingError as exc:
            return ("REJECTED", str(exc))
        except Exception as exc:
            return ("ERROR", f"{type(exc).__name__}: {exc}")
        finally:
            db.session.remove()

with ThreadPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(attempt_booking, (1, 2)))

with app.app_context():
    reservations = db.session.scalar(
        select(func.count(Reservation.id))
        .where(Reservation.room_id == room_id)
    )
    nights = db.session.scalar(
        select(func.count(RoomNight.id))
        .where(RoomNight.room_id == room_id)
    )

    print("Results:", results)
    print("Reservations:", reservations)
    print("Occupied nights:", nights)

    assert sum(r[0] == "SUCCESS" for r in results) == 1
    assert sum(r[0] == "REJECTED" for r in results) == 1
    assert reservations == 1
    assert nights == 2

    print("PASS: Concurrent double booking prevented.")
