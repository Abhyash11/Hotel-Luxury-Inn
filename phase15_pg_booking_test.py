import getpass
import os
from datetime import date, timedelta
from uuid import uuid4

from sqlalchemy import create_engine, select, func
from sqlalchemy.engine import URL

password = getpass.getpass("PostgreSQL password: ")

url = URL.create(
    "postgresql+psycopg2",
    username="postgres",
    password=password,
    host="127.0.0.1",
    port=5432,
    database="hotel_luxury_inn_workflow_test",
)

engine = create_engine(url)

# Configure Flask before importing the application.
os.environ["APP_ENV"] = "development"
os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
os.environ["SECRET_KEY"] = "temporary-postgresql-booking-test-secret"

from app import create_app
from app.extensions import db
from app.models.hotel import RoomType, Room, Reservation, RoomNight
from app.services.hotel import create_reservation, BookingError

app = create_app("development")

with engine.connect() as connection:
    database = connection.exec_driver_sql(
        "SELECT current_database()"
    ).scalar_one()

    if database != "hotel_luxury_inn_workflow_test":
        raise RuntimeError("Wrong database. Test stopped.")

    revision = connection.exec_driver_sql(
        "SELECT version_num FROM alembic_version"
    ).scalar_one()

    if revision != "e14b20261027":
        raise RuntimeError("Unexpected migration version. Test stopped.")

    connection.commit()

    transaction = connection.begin()

    try:
        with app.app_context():
            db.session.remove()
            db.session.configure(
                bind=connection,
                join_transaction_mode="create_savepoint",
            )

            token = uuid4().hex[:8]
            room_type = RoomType(
                name="PG Booking Test " + token,
                base_rate_cents=500000,
                max_adults=2,
                max_guests=3,
                active=True,
            )
            db.session.add(room_type)
            db.session.flush()

            room = Room(
                room_number="T" + token,
                room_type_id=room_type.id,
                active=True,
                housekeeping_status="clean",
            )
            db.session.add(room)
            db.session.flush()

            check_in = date.today() + timedelta(days=7)
            check_out = check_in + timedelta(days=2)

            reservation = create_reservation(
                room_type=room_type,
                check_in=check_in,
                check_out=check_out,
                adults=2,
                children=0,
                guest_name="PostgreSQL Test Guest",
                guest_email="pg-booking-test@example.invalid",
            )

            assert reservation.total_cents == 1000000
            assert reservation.status == "pending"

            booked_nights = db.session.scalars(
                select(RoomNight).where(
                    RoomNight.reservation_id == reservation.id
                )
            ).all()

            assert len(booked_nights) == 2

            print("First booking: PASSED")
            print("Total: NPR 10,000.00")
            print("Booked nights:", len(booked_nights))

            try:
                create_reservation(
                    room_type=room_type,
                    check_in=check_in,
                    check_out=check_out,
                    adults=2,
                    children=0,
                    guest_name="Second Test Guest",
                    guest_email="second-pg-test@example.invalid",
                )
            except BookingError:
                print("Double-booking prevention: PASSED")
            else:
                raise AssertionError("Double booking was incorrectly allowed.")

            reservation_count = db.session.scalar(
                select(func.count(Reservation.id)).where(
                    Reservation.room_type_id == room_type.id
                )
            )

            assert reservation_count == 1
            assert transaction.is_active, "Outer transaction was unexpectedly closed."

            print("Reservation count: 1")
            print("POSTGRESQL HOTEL BOOKING WORKFLOW PASSED!")

            db.session.remove()

    finally:
        if transaction.is_active:
            transaction.rollback()
            print("Outer test transaction rolled back.")
        else:
            print("WARNING: Outer transaction was not active.")

engine.dispose()
