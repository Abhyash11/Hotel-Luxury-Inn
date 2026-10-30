import os
import subprocess
import sys


def test_production_rejects_short_secret_on_fresh_startup():
    env = os.environ.copy()
    env.update({
        "APP_ENV": "production",
        "SECRET_KEY": "short",
        "DATABASE_URL": "postgresql://test:test@localhost/hotel_test",
    })

    result = subprocess.run(
        [sys.executable, "-c", "from app import create_app; create_app()"],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )

    assert result.returncode != 0
    assert "SECRET_KEY" in result.stderr


def test_production_rejects_missing_secret_on_fresh_startup():
    env = os.environ.copy()
    env.update({
        "APP_ENV": "production",
        "SECRET_KEY": "",
        "DATABASE_URL": "postgresql://test:test@localhost/hotel_test",
    })

    result = subprocess.run(
        [sys.executable, "-c", "from app import create_app; create_app()"],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )

    assert result.returncode != 0
    assert "SECRET_KEY" in result.stderr
