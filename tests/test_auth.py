from sqlalchemy import select

from app.extensions import db
from app.models import AuditLog, User
from app.models.user import ROLE_ADMIN, ROLE_CUSTOMER, STAFF_ROLES

GOOD_PASSWORD = "CorrectHorse123"
EMAIL = "guest@hotelguest.com"


def log_in(client, email=EMAIL, password=GOOD_PASSWORD, url="/auth/login"):
    return client.post(url, data={"email": email, "password": password})


def find_user(email):
    return db.session.scalar(select(User).where(User.email == email))


def register_data(**changes):
    data = {
        "full_name": "Asha Guest",
        "email": "Asha@HotelGuest.com",
        "phone": "",
        "password": GOOD_PASSWORD,
        "confirm": GOOD_PASSWORD,
    }
    data.update(changes)
    return data


def test_register_creates_customer_with_hashed_password(client):
    response = client.post("/auth/register", data=register_data())
    assert response.status_code == 302
    user = find_user("asha@hotelguest.com")
    assert user is not None
    assert user.role == ROLE_CUSTOMER
    assert user.password_hash != GOOD_PASSWORD
    assert GOOD_PASSWORD not in user.password_hash


def test_register_cannot_choose_role(client):
    client.post("/auth/register", data=register_data(role="admin"))
    assert find_user("asha@hotelguest.com").role == ROLE_CUSTOMER


def test_register_rejects_short_password(client):
    response = client.post(
        "/auth/register", data=register_data(password="short", confirm="short")
    )
    assert response.status_code == 200
    assert find_user("asha@hotelguest.com") is None


def test_register_rejects_duplicate_email(client, make_user):
    make_user(email="asha@hotelguest.com")
    response = client.post("/auth/register", data=register_data())
    assert response.status_code == 200
    assert b"already exists" in response.data


def test_password_check_works_and_hash_is_not_plaintext(make_user):
    user = make_user()
    assert user.check_password(GOOD_PASSWORD)
    assert not user.check_password("wrong-password")
    assert user.password_hash != GOOD_PASSWORD


def test_login_success_goes_to_account(client, make_user):
    make_user()
    response = log_in(client)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/account")
    assert client.get("/auth/account").status_code == 200


def test_login_wrong_password_fails(client, make_user):
    make_user()
    response = log_in(client, password="WrongPassword999")
    assert response.status_code == 200
    assert b"Invalid email or password" in response.data
    assert client.get("/auth/account").status_code == 302


def test_login_unknown_email_fails_with_same_message(client):
    response = log_in(client, email="nobody@hotelguest.com")
    assert response.status_code == 200
    assert b"Invalid email or password" in response.data


def test_inactive_user_cannot_login(client, make_user):
    make_user(active=False)
    response = log_in(client)
    assert response.status_code == 200
    assert b"Invalid email or password" in response.data


def test_login_ignores_external_next_url(client, make_user):
    make_user()
    response = log_in(client, url="/auth/login?next=https://evil.example/steal")
    assert response.status_code == 302
    assert "evil" not in response.headers["Location"]


def test_logout_requires_post_and_ends_session(client, make_user):
    make_user()
    log_in(client)
    assert client.get("/auth/logout").status_code == 405
    assert client.get("/auth/account").status_code == 200
    assert client.post("/auth/logout").status_code == 302
    assert client.get("/auth/account").status_code == 302


def test_anonymous_user_is_sent_to_login(client):
    response = client.get("/admin/")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_customer_cannot_open_admin_area(client, make_user):
    make_user()
    log_in(client)
    assert client.get("/admin/").status_code == 403


def test_every_staff_role_can_open_dashboard(app, make_user):
    for index, role in enumerate(STAFF_ROLES):
        email = "staff" + str(index) + "@hotelstaff.com"
        make_user(email=email, role=role)
        staff_client = app.test_client()
        log_in(staff_client, email=email)
        assert staff_client.get("/admin/").status_code == 200


def test_failed_login_is_audited(client, make_user):
    make_user()
    log_in(client, password="WrongPassword999")
    entry = db.session.scalar(
        select(AuditLog).where(AuditLog.action == "login_failed")
    )
    assert entry is not None
    assert "WrongPassword999" not in (entry.detail or "")


def test_csrf_blocks_post_without_token(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post(
        "/auth/login", data={"email": EMAIL, "password": GOOD_PASSWORD}
    )
    assert response.status_code == 400


def test_create_admin_command_makes_admin(app):
    runner = app.test_cli_runner()
    result = runner.invoke(
        args=["create-admin"],
        input="Owner One\nowner@hotelowner.com\nStrongPass123\nStrongPass123\n",
    )
    assert result.exit_code == 0, result.output
    admin = find_user("owner@hotelowner.com")
    assert admin is not None
    assert admin.role == ROLE_ADMIN


def test_create_admin_refuses_when_admin_exists(app, make_user):
    make_user(email="first@hotelowner.com", role=ROLE_ADMIN)
    runner = app.test_cli_runner()
    result = runner.invoke(
        args=["create-admin"],
        input="Second Owner\nsecond@hotelowner.com\nStrongPass123\nStrongPass123\n",
    )
    assert result.exit_code != 0
    assert find_user("second@hotelowner.com") is None


def test_create_admin_rejects_short_password(app):
    runner = app.test_cli_runner()
    result = runner.invoke(
        args=["create-admin"],
        input="Owner One\nowner@hotelowner.com\nshort\nshort\n",
    )
    assert result.exit_code != 0
    assert find_user("owner@hotelowner.com") is None
