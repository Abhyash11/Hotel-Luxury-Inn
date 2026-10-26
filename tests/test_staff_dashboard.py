from app.extensions import db
from app.models.restaurant import RestaurantOrder
from app.models.restaurant_payment import RestaurantPayment
from app.models.user import ROLE_CUSTOMER, ROLE_MANAGER, ROLE_RESTAURANT, ROLE_KITCHEN


def _login(client, user):
    from flask_login import login_user

    with client.application.test_request_context("/"):
        login_user(user)

    with client.session_transaction() as session:
        session["_user_id"] = str(user.id)
        session["_fresh"] = True
        session["_id"] = None


def test_manager_dashboard_has_management_stats(app, client, make_user):
    user = make_user(role=ROLE_MANAGER)
    _login(client, user)
    response = client.get("/admin/")
    assert response.status_code == 200
    assert b"Management Overview" in response.data
    assert b"Restaurant Overview" in response.data
    assert b"Hotel Overview" in response.data


def test_restaurant_dashboard_hides_management_stats(app, client, make_user):
    user = make_user(role=ROLE_RESTAURANT)
    _login(client, user)
    response = client.get("/admin/")
    assert response.status_code == 200
    assert b"Restaurant Overview" in response.data
    assert b"Management Overview" not in response.data
    assert b"Hotel Overview" not in response.data


def test_kitchen_dashboard_has_orders_not_cash(app, client, make_user):
    user = make_user(role=ROLE_KITCHEN)
    _login(client, user)
    response = client.get("/admin/")
    assert response.status_code == 200
    assert b"Restaurant Overview" in response.data
    assert b"Recorded Restaurant Cash Collections" not in response.data


def test_customer_cannot_access_dashboard(app, client, make_user):
    user = make_user(role=ROLE_CUSTOMER)
    _login(client, user)
    response = client.get("/admin/")
    assert response.status_code == 403


def test_manager_cash_stat_counts_only_recorded_cash(app, client, make_user):
    manager = make_user(role=ROLE_MANAGER)
    order = RestaurantOrder(
        order_type="takeaway", created_by_id=manager.id,
        status="served", total_cents=30000,
    )
    db.session.add(order)
    db.session.flush()
    payment = RestaurantPayment(
        order_id=order.id, received_by_id=manager.id,
        method="cash", amount_cents=30000,
        cash_received_cents=50000, change_cents=20000,
    )
    db.session.add(payment)
    db.session.commit()
    _login(client, manager)

    response = client.get("/admin/")
    assert response.status_code == 200
    assert b"NPR 300.00" in response.data
