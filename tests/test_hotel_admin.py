from datetime import date, timedelta

from sqlalchemy import func, select

from app.extensions import db
from app.models import AuditLog
from app.models.hotel import RatePeriod, Room, RoomBlock, RoomType
from app.models.user import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_MANAGER, ROLE_RECEPTION
from app.services.hotel import available_rooms, create_reservation, price_stay

PASSWORD = "CorrectHorse123"

TYPE_DATA = {
    "name": "Suite",
    "description": "",
    "amenities": "WiFi\nTV",
    "base_rate": "120.50",
    "max_adults": "2",
    "max_guests": "4",
}


def login_as(app, make_user, role):
    email = role + "@hotelstaff.com"
    make_user(email=email, role=role)
    client = app.test_client()
    client.post("/auth/login", data={"email": email, "password": PASSWORD})
    return client


def make_type(name="Standard"):
    room_type = RoomType(
        name=name, base_rate_cents=10000, max_adults=2, max_guests=3
    )
    db.session.add(room_type)
    db.session.commit()
    return room_type


def make_room(room_type, number="101"):
    room = Room(room_number=number, room_type_id=room_type.id)
    db.session.add(room)
    db.session.commit()
    return room


def count(model):
    return db.session.scalar(select(func.count()).select_from(model))


def test_anonymous_is_sent_to_login(client):
    response = client.get("/admin/hotel/types")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_customer_cannot_manage_hotel(app, make_user):
    client = login_as(app, make_user, ROLE_CUSTOMER)
    assert client.get("/admin/hotel/types").status_code == 403
    assert client.post("/admin/hotel/types/new", data=TYPE_DATA).status_code == 403


def test_receptionist_cannot_manage_hotel_setup(app, make_user):
    client = login_as(app, make_user, ROLE_RECEPTION)
    assert client.get("/admin/hotel/rooms").status_code == 403
    assert client.post("/admin/hotel/types/new", data=TYPE_DATA).status_code == 403
    assert count(RoomType) == 0


def test_manager_can_open_room_types(app, make_user):
    client = login_as(app, make_user, ROLE_MANAGER)
    assert client.get("/admin/hotel/types").status_code == 200


def test_create_room_type_stores_price_in_cents(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    response = client.post("/admin/hotel/types/new", data=TYPE_DATA)
    assert response.status_code == 302
    room_type = db.session.scalar(select(RoomType).where(RoomType.name == "Suite"))
    assert room_type.base_rate_cents == 12050
    assert room_type.max_guests == 4


def test_room_type_rejects_fewer_guests_than_adults(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    data = dict(TYPE_DATA, max_adults="3", max_guests="2")
    response = client.post("/admin/hotel/types/new", data=data)
    assert response.status_code == 200
    assert count(RoomType) == 0


def test_room_type_name_must_be_unique_ignoring_case(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    make_type("Suite")
    response = client.post("/admin/hotel/types/new", data=dict(TYPE_DATA, name="suite"))
    assert response.status_code == 200
    assert b"already exists" in response.data
    assert count(RoomType) == 1


def test_edit_room_type_shows_current_values_and_saves(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room_type = make_type()
    page = client.get("/admin/hotel/types/" + str(room_type.id) + "/edit")
    assert page.status_code == 200
    assert b'value="100.00"' in page.data
    data = dict(TYPE_DATA, name="Standard Plus", base_rate="110.00")
    response = client.post("/admin/hotel/types/" + str(room_type.id) + "/edit", data=data)
    assert response.status_code == 302
    db.session.refresh(room_type)
    assert room_type.name == "Standard Plus"
    assert room_type.base_rate_cents == 11000


def test_room_type_can_be_deactivated_and_restored(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room_type = make_type()
    url = "/admin/hotel/types/" + str(room_type.id) + "/toggle"
    client.post(url)
    db.session.refresh(room_type)
    assert room_type.active is False
    client.post(url)
    db.session.refresh(room_type)
    assert room_type.active is True


def test_create_room(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room_type = make_type()
    data = {
        "room_number": "305",
        "floor": "3",
        "room_type_id": str(room_type.id),
        "notes": "",
    }
    response = client.post("/admin/hotel/rooms/new", data=data)
    assert response.status_code == 302
    room = db.session.scalar(select(Room).where(Room.room_number == "305"))
    assert room.floor == 3
    assert room.room_type_id == room_type.id


def test_duplicate_room_number_is_rejected(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room_type = make_type()
    make_room(room_type, "101")
    data = {"room_number": "101", "floor": "", "room_type_id": str(room_type.id), "notes": ""}
    response = client.post("/admin/hotel/rooms/new", data=data)
    assert response.status_code == 200
    assert b"already used" in response.data
    assert count(Room) == 1


def test_cannot_deactivate_room_with_upcoming_booking(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room_type = make_type()
    room = make_room(room_type, "201")
    start = date.today() + timedelta(days=7)
    create_reservation(
        room_type=room_type,
        check_in=start,
        check_out=start + timedelta(days=2),
        adults=2,
        guest_name="Guest",
        guest_email="guest@hotelguest.com",
    )
    response = client.post("/admin/hotel/rooms/" + str(room.id) + "/toggle")
    assert response.status_code == 302
    db.session.refresh(room)
    assert room.active is True


def test_empty_room_can_be_deactivated(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room = make_room(make_type(), "202")
    client.post("/admin/hotel/rooms/" + str(room.id) + "/toggle")
    db.session.refresh(room)
    assert room.active is False


def test_seasonal_price_changes_the_stay_price(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room_type = make_type()
    data = {
        "name": "Festival",
        "start_date": "2031-03-01",
        "end_date": "2031-03-03",
        "nightly_rate": "150.00",
    }
    response = client.post("/admin/hotel/types/" + str(room_type.id) + "/rates", data=data)
    assert response.status_code == 302
    rates = price_stay(room_type, date(2031, 3, 1), date(2031, 3, 4))
    assert rates == [15000, 15000, 10000]


def test_seasonal_price_end_must_be_after_start(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room_type = make_type()
    data = {
        "name": "Bad",
        "start_date": "2031-03-05",
        "end_date": "2031-03-05",
        "nightly_rate": "150.00",
    }
    response = client.post("/admin/hotel/types/" + str(room_type.id) + "/rates", data=data)
    assert response.status_code == 200
    assert count(RatePeriod) == 0


def test_seasonal_price_can_be_removed(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room_type = make_type()
    period = RatePeriod(
        room_type_id=room_type.id,
        name="Old",
        start_date=date(2031, 3, 1),
        end_date=date(2031, 3, 3),
        nightly_rate_cents=15000,
    )
    db.session.add(period)
    db.session.commit()
    response = client.post("/admin/hotel/rates/" + str(period.id) + "/delete")
    assert response.status_code == 302
    assert count(RatePeriod) == 0


def test_block_keeps_room_unbookable_until_removed(app, make_user):
    client = login_as(app, make_user, ROLE_MANAGER)
    room_type = make_type()
    room = make_room(room_type, "101")
    start = date.today() + timedelta(days=3)
    end = start + timedelta(days=3)
    data = {
        "room_id": str(room.id),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "reason": "Plumbing",
    }
    assert client.post("/admin/hotel/blocks", data=data).status_code == 302
    assert available_rooms(room_type.id, start, end) == []
    block = db.session.scalar(select(RoomBlock))
    response = client.post("/admin/hotel/blocks/" + str(block.id) + "/remove")
    assert response.status_code == 302
    assert len(available_rooms(room_type.id, start, end)) == 1


def test_block_is_refused_when_room_is_booked(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    room_type = make_type()
    room = make_room(room_type, "101")
    start = date.today() + timedelta(days=5)
    end = start + timedelta(days=2)
    create_reservation(
        room_type=room_type,
        check_in=start,
        check_out=end,
        adults=2,
        guest_name="Guest",
        guest_email="guest@hotelguest.com",
    )
    data = {
        "room_id": str(room.id),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "reason": "Repainting",
    }
    response = client.post("/admin/hotel/blocks", data=data)
    assert response.status_code == 200
    assert b"already has bookings" in response.data
    assert count(RoomBlock) == 0


def test_admin_changes_are_audited(app, make_user):
    client = login_as(app, make_user, ROLE_ADMIN)
    client.post("/admin/hotel/types/new", data=TYPE_DATA)
    entry = db.session.scalar(
        select(AuditLog).where(AuditLog.action == "room_type_created")
    )
    assert entry is not None
    assert entry.detail == "Suite"
