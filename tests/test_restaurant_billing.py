import pytest
from app.extensions import db
from app.models.restaurant import RestaurantOrder
from app.models.restaurant_payment import RestaurantPayment
from app.services.restaurant_billing import CashPaymentError, record_cash_payment
from app.models.user import ROLE_RESTAURANT, ROLE_RECEPTION

def test_cash_and_duplicate_protection(app, make_user):
    user = make_user()
    order = RestaurantOrder(order_type="takeaway", created_by_id=user.id,
                            status="served", total_cents=75000)
    db.session.add(order)
    db.session.commit()
    payment = record_cash_payment(order=order, received_by_id=user.id,
                                  cash_received_cents=100000)
    assert payment.change_cents == 25000
    with pytest.raises(CashPaymentError):
        record_cash_payment(order=order, received_by_id=user.id,
                            cash_received_cents=100000)
    assert RestaurantPayment.query.count() == 1

def test_unserved_order_cannot_be_paid(app, make_user):
    user = make_user()
    order = RestaurantOrder(order_type="takeaway", created_by_id=user.id,
                            status="open", total_cents=10000)
    db.session.add(order)
    db.session.commit()
    with pytest.raises(CashPaymentError):
        record_cash_payment(order=order, received_by_id=user.id,
                            cash_received_cents=10000)

def test_cash_insufficient(app, make_user):
    user = make_user()
    order = RestaurantOrder(order_type="takeaway", created_by_id=user.id,
                            status="served", total_cents=10000)
    db.session.add(order)
    db.session.commit()
    with pytest.raises(CashPaymentError):
        record_cash_payment(order=order, received_by_id=user.id,
                            cash_received_cents=5000)

def _login(client, user):
    from flask_login import login_user

    with client.application.test_request_context("/"):
        login_user(user)

    with client.session_transaction() as session:
        session["_user_id"] = str(user.id)
        session["_fresh"] = True
        session["_id"] = None

def test_restaurant_bill_printable(app, client, make_user):
    user = make_user(role=ROLE_RESTAURANT)
    order = RestaurantOrder(order_type="takeaway", created_by_id=user.id,
                            status="open", total_cents=0)
    db.session.add(order)
    db.session.commit()
    _login(client, user)
    response = client.get(f"/admin/restaurant/orders/{order.id}/bill")
    assert response.status_code == 200
    assert b"NOT A PAYMENT RECEIPT" in response.data

def test_demo_never_records_payment(app, client, make_user):
    user = make_user(role=ROLE_RESTAURANT)
    order = RestaurantOrder(order_type="takeaway", created_by_id=user.id,
                            status="served", total_cents=10000)
    db.session.add(order)
    db.session.commit()
    _login(client, user)
    response = client.get(f"/admin/restaurant/orders/{order.id}/demo-payment?provider=esewa")
    assert response.status_code == 200
    assert b"SIMULATION ONLY" in response.data
    assert RestaurantPayment.query.count() == 0

def test_hotel_confirmation_requires_login(client):
    response = client.get("/admin/hotel/reservations/1/print")
    assert response.status_code in (302, 401)

def test_restaurant_staff_cannot_print_hotel_confirmation(app, client, make_user):
    user = make_user(role=ROLE_RESTAURANT)
    _login(client, user)
    response = client.get("/admin/hotel/reservations/1/print")
    assert response.status_code == 403
