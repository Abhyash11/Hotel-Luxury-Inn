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
