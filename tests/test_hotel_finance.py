from app.models.hotel_expense import HotelExpense


def test_hotel_expense_table_exists(app):
    with app.app_context():
        assert HotelExpense.__tablename__ == "hotel_expenses"
        assert "amount_cents" in HotelExpense.__table__.columns
        assert "expense_date" in HotelExpense.__table__.columns
        assert "created_by_id" in HotelExpense.__table__.columns


def test_finance_route_is_registered(app):
    with app.app_context():
        rules = {
            rule.rule: rule
            for rule in app.url_map.iter_rules()
        }

        assert "/admin/finance" in rules
        assert "GET" in rules["/admin/finance"].methods
        assert "POST" in rules["/admin/finance"].methods


def test_anonymous_user_cannot_access_finance(client):
    response = client.get("/admin/finance")
    assert response.status_code in (302, 401, 403)


def test_anonymous_user_cannot_record_expense(client):
    response = client.post(
        "/admin/finance",
        data={
            "description": "Electricity",
            "category": "utilities",
            "amount": "1500.00",
            "expense_date": "2026-11-03",
        },
    )
    assert response.status_code in (302, 401, 403, 400)
from datetime import date

from app.extensions import db
from app.models.hotel_expense import HotelExpense


def login_as(client, make_user, role="admin"):
    email = f"{role}@finance-test.com"
    password = "CorrectHorse123"

    make_user(
        email=email,
        password=password,
        role=role,
    )

    response = client.post(
        "/auth/login",
        data={
            "email": email,
            "password": password,
        },
    )

    assert response.status_code == 302
    assert "/auth/login" not in response.headers.get("Location", "")


def test_finance_rejects_invalid_amount(app, client, make_user):
    login_as(client, make_user)

    response = client.post(
        "/admin/finance",
        data={
            "description": "Electricity",
            "category": "utilities",
            "amount": "-100.00",
            "expense_date": "2026-11-03",
        },
    )

    assert response.status_code == 400

    with app.app_context():
        assert db.session.query(HotelExpense).count() == 0


def test_admin_can_record_hotel_expense(app, client, make_user):
    login_as(client, make_user)

    response = client.post(
        "/admin/finance",
        data={
            "description": "Electricity",
            "category": "utilities",
            "amount": "1500.00",
            "expense_date": "2026-11-03",
        },
    )

    assert response.status_code == 302

    with app.app_context():
        expense = db.session.query(HotelExpense).one()

        assert expense.description == "Electricity"
        assert expense.category == "utilities"
        assert expense.amount_cents == 150000
        assert expense.expense_date == date(2026, 11, 3)


def test_receptionist_cannot_access_finance(client, make_user):
    login_as(client, make_user, role="receptionist")

    response = client.get("/admin/finance")

    assert response.status_code == 403


def test_manager_can_access_finance(client, make_user):
    login_as(client, make_user, role="manager")

    response = client.get("/admin/finance")

    assert response.status_code == 200
