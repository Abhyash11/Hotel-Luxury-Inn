from pathlib import Path

from app import create_app


def test_homepage_has_hotel_contact_details():
    app = create_app()
    with app.test_client() as client:
        response = client.get("/")
        assert response.status_code == 200
        assert b"9811028935" in response.data
        assert b"hotel@luxuryinn.np" in response.data
        assert b"Airport, Kathmandu, Nepal" in response.data


def test_homepage_has_booking_link():
    app = create_app()
    with app.test_client() as client:
        response = client.get("/")
        assert response.status_code == 200
        assert b"EXPLORE OUR ROOMS" in response.data


def test_print_templates_use_recorded_staff():
    bill = Path("app/templates/admin/restaurant/bill.html").read_text(
        encoding="utf-8"
    )
    receipt = Path("app/templates/admin/restaurant/receipt.html").read_text(
        encoding="utf-8"
    )

    assert "order.created_by.full_name" in bill
    assert "payment.received_by.full_name" in receipt
    assert "NOT A PAYMENT RECEIPT" in bill
    assert "CASH PAYMENT RECORDED" in receipt


def test_print_stylesheet_exists():
    css = Path("app/static/css/luxury.css").read_text(
        encoding="utf-8"
    )
    assert "@media print" in css
    assert ".document-paper" in css
    assert ".confirmation-paper" in css
