import pytest

from app import create_app
from app.config import ProductionConfig


def test_home_page_loads(client, app):
    response = client.get("/")
    assert response.status_code == 200
    assert app.config["BUSINESS_NAME"].encode() in response.data


def test_health_check_reports_database_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "database": "ok"}


def test_unknown_page_shows_friendly_404(client):
    response = client.get("/this-page-does-not-exist")
    assert response.status_code == 404
    assert b"404" in response.data
    assert b"Traceback" not in response.data


def test_security_headers_are_set(client):
    response = client.get("/")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"


def test_testing_mode_uses_in_memory_database(app):
    assert app.config["SQLALCHEMY_DATABASE_URI"] == "sqlite:///:memory:"


def test_production_config_is_locked_down(monkeypatch):
    monkeypatch.setattr(
        ProductionConfig,
        "RATELIMIT_STORAGE_URI",
        "redis://localhost:6379/0",
    )
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://test:test@localhost:5432/hotel_test",
    )
    monkeypatch.setattr(
        ProductionConfig,
        "SECRET_KEY",
        "test-secret-key-that-is-long-enough-for-production-checks",
    )

    app = create_app("production")
    assert app.config["DEBUG"] is False
    assert app.config["SESSION_COOKIE_SECURE"] is True


def test_missing_secret_key_stops_the_app(monkeypatch):
    monkeypatch.setattr(ProductionConfig, "SECRET_KEY", None, raising=False)
    with pytest.raises(RuntimeError):
        create_app("production")
