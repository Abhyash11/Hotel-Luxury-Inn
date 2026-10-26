from app import create_app


def test_restaurant_routes_registered(app):
    endpoints = {rule.endpoint for rule in app.url_map.iter_rules()}

    assert "admin.restaurant_orders" in endpoints
    assert "admin.restaurant_order_new" in endpoints
    assert "admin.restaurant_order_detail" in endpoints
    assert "admin.restaurant_order_add_item" in endpoints
    assert "admin.restaurant_order_status" in endpoints


def test_restaurant_orders_requires_login(client):
    response = client.get("/admin/restaurant/orders")

    assert response.status_code in (302, 401)


def test_new_order_requires_login(client):
    response = client.get("/admin/restaurant/orders/new")

    assert response.status_code in (302, 401)


def test_order_detail_requires_login(client):
    response = client.get("/admin/restaurant/orders/1")

    assert response.status_code in (302, 401)


def test_add_item_requires_login(client):
    response = client.post("/admin/restaurant/orders/1/items")

    assert response.status_code in (302, 400, 401)


def test_change_status_requires_login(client):
    response = client.post("/admin/restaurant/orders/1/status")

    assert response.status_code in (302, 400, 401)


import re

from app.extensions import db
from app.models.restaurant import MenuCategory, MenuItem, RestaurantOrder, RestaurantTable
from app.models.user import ROLE_CUSTOMER, ROLE_RESTAURANT


def _login(client, user):
    from flask_login import login_user

    with client.application.test_request_context("/"):
        login_user(user)

    with client.session_transaction() as session:
        session["_user_id"] = str(user.id)
        session["_fresh"] = True
        session["_id"] = None


def _csrf(client, path):
    response = client.get(path)
    assert response.status_code == 200
    match = re.search(
        rb'name="csrf_token" value="([^"]+)"',
        response.data,
    )
    assert match is not None
    return match.group(1).decode()


def test_staff_full_restaurant_order_workflow(app, client, make_user):
    staff = make_user(role=ROLE_RESTAURANT)
    category = MenuCategory(name="Snacks")
    table = RestaurantTable(table_number="T01", capacity=4)
    db.session.add_all([category, table])
    db.session.flush()

    item = MenuItem(
        category_id=category.id,
        name="Chicken Momo",
        price_cents=25000,
    )
    db.session.add(item)
    db.session.commit()

    _login(client, staff)

    token = _csrf(client, "/admin/restaurant/orders/new")

    response = client.post(
        "/admin/restaurant/orders/new",
        data={
            "csrf_token": token,
            "order_type": "dine_in",
            "table_id": str(table.id),
        },
        follow_redirects=False,
    )
    assert response.status_code == 302

    order = RestaurantOrder.query.one()
    assert order.table_id == table.id
    assert order.status == "open"

    detail_url = f"/admin/restaurant/orders/{order.id}"
    token = _csrf(client, detail_url)

    response = client.post(
        detail_url + "/items",
        data={
            "csrf_token": token,
            "menu_item_id": str(item.id),
            "quantity": "2",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302

    db.session.refresh(order)
    assert order.total_cents == 50000
    assert len(order.items) == 1

    token = _csrf(client, detail_url)

    response = client.post(
        detail_url + "/status",
        data={
            "csrf_token": token,
            "status": "submitted",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302

    db.session.refresh(order)
    assert order.status == "submitted"


def test_customer_cannot_access_restaurant_orders(app, client, make_user):
    customer = make_user(role=ROLE_CUSTOMER)
    _login(client, customer)

    response = client.get("/admin/restaurant/orders")
    assert response.status_code == 403


def test_restaurant_post_without_csrf_rejected(app, client, make_user):
    staff = make_user(role=ROLE_RESTAURANT)
    _login(client, staff)

    original_csrf = app.config.get("WTF_CSRF_ENABLED", True)
    app.config["WTF_CSRF_ENABLED"] = True

    try:
        response = client.post(
            "/admin/restaurant/orders/new",
            data={"order_type": "takeaway"},
        )

        assert response.status_code == 400
        assert RestaurantOrder.query.count() == 0
    finally:
        app.config["WTF_CSRF_ENABLED"] = original_csrf
