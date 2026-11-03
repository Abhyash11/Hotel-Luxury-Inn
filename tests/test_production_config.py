import pytest

from app import create_app
from app.config import ProductionConfig


def test_production_rejects_missing_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(
        ProductionConfig,
        "SECRET_KEY",
        "a-secure-looking-test-key-with-more-than-32-characters",
    )

    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app("production")


def test_production_rejects_sqlite(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///app.db")
    monkeypatch.setattr(
        ProductionConfig,
        "SECRET_KEY",
        "a-secure-looking-test-key-with-more-than-32-characters",
    )

    with pytest.raises(RuntimeError, match="PostgreSQL"):
        create_app("production")


def test_production_rejects_short_secret(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://test:test@localhost:5432/hotel_test",
    )
    monkeypatch.setattr(ProductionConfig, "SECRET_KEY", "short")

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")


def test_production_uses_current_database_url(monkeypatch):
    from sqlalchemy.engine import make_url

    monkeypatch.setattr(
        ProductionConfig,
        "RATELIMIT_STORAGE_URI",
        "redis://localhost:6379/0",
    )

    database_url = (
        "postgresql://test:test@localhost:5432/hotel_consistency_test"
    )

    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr(
        ProductionConfig,
        "SECRET_KEY",
        "a-long-random-looking-key-for-testing-only-123456789",
    )

    app = create_app("production")

    configured_url = make_url(
        app.config["SQLALCHEMY_DATABASE_URI"]
    )

    assert configured_url == make_url(database_url)
    assert app.config["SESSION_COOKIE_SECURE"] is True

def test_production_rejects_memory_rate_limit_storage(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://test:test@localhost:5432/hotel_test",
    )
    monkeypatch.setattr(
        ProductionConfig,
        "SECRET_KEY",
        "a-long-random-looking-key-for-testing-only-123456789",
    )
    monkeypatch.setattr(
        ProductionConfig,
        "RATELIMIT_STORAGE_URI",
        "memory://",
    )

    with pytest.raises(RuntimeError, match="RATELIMIT_STORAGE_URI"):
        create_app("production")
