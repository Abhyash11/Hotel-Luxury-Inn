from app import create_app
from app.extensions import db
from app.models.user import User, ROLE_CUSTOMER
from app.services.customer_email import make_reset_token, verify_reset_token


def test_reset_token_single_use_and_invalidated_by_password_change():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        try:
            user = User(email="phase23b@example.com", full_name="Customer", role=ROLE_CUSTOMER)
            user.set_password("initial-password-123")
            db.session.add(user)
            db.session.commit()
            token = make_reset_token(user)
            assert verify_reset_token(token).id == user.id
            user.set_password("changed-password-123")
            db.session.commit()
            assert verify_reset_token(token) is None
            assert verify_reset_token("bad-token") is None
        finally:
            db.session.remove()
            db.drop_all()


def test_forgot_password_page_available():
    app = create_app("testing")
    with app.test_client() as client:
        response = client.get("/auth/forgot-password")
        assert response.status_code == 200
        assert b"Forgot password" in response.data
