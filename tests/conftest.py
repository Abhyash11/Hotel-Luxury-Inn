import pytest

from app import create_app
from app.extensions import db
from app.models.user import ROLE_CUSTOMER, User


@pytest.fixture()
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def make_user(app):
    def _make(
        email="guest@hotelguest.com",
        password="CorrectHorse123",
        role=ROLE_CUSTOMER,
        full_name="Test User",
        active=True,
    ):
        user = User(email=email, full_name=full_name, role=role, active=active)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    return _make
