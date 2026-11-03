import os

from flask import Flask, render_template, session
from werkzeug.exceptions import HTTPException

from .config import config_by_name
from .extensions import csrf, db, limiter, login_manager, migrate


def create_app(config_name=None):
    config_name = config_name or os.environ.get("APP_ENV", "development")
    if config_name not in config_by_name:
        raise RuntimeError("Unknown config name: " + str(config_name))

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_by_name[config_name])

    if config_name != "testing":
        from .config import _database_url

        app.config["SQLALCHEMY_DATABASE_URI"] = _database_url()

    if config_name == "production":
        secret = app.config.get("SECRET_KEY")
        database_url = os.environ.get("DATABASE_URL", "").strip()

        if not isinstance(secret, str) or len(secret) < 32:
            raise RuntimeError(
                "Production requires a SECRET_KEY of at least 32 characters."
            )

        if secret.lower() in {
            "change-me",
            "replace-me",
            "test-only-key-not-a-real-secret",
        }:
            raise RuntimeError("Unsafe production SECRET_KEY.")

        if not database_url.startswith(
            ("postgresql://", "postgresql+psycopg2://", "postgres://")
        ):
            raise RuntimeError(
                "Production requires an explicit PostgreSQL DATABASE_URL."
            )
        storage_uri = app.config.get("RATELIMIT_STORAGE_URI", "")
        if not isinstance(storage_uri, str) or not storage_uri.startswith(
            ("redis://", "rediss://", "redis+unix://")
        ):
            raise RuntimeError(
                "Production requires Redis RATELIMIT_STORAGE_URI."
            )
    elif not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is missing. Add it to your .env file.")

    db.init_app(app)
    migrate.init_app(app, db, render_as_batch=True)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to continue."
    login_manager.login_message_category = "info"
    login_manager.session_protection = "strong"
    csrf.init_app(app)
    limiter.init_app(app)

    from . import models  # noqa: F401  (registers the tables and user loader)
    from .admin import bp as admin_bp
    from .auth import bp as auth_bp
    from .auth.cli import register_cli
    from .public import bp as public_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    register_cli(app)

    register_error_handlers(app)
    register_security_headers(app, config_name)

    @app.context_processor
    def inject_business():
        from .currency import SUPPORTED_CURRENCIES

        selected = session.get("display_currency", app.config["CURRENCY"])
        if selected not in SUPPORTED_CURRENCIES:
            selected = app.config["CURRENCY"]

        return {
            "business_name": app.config["BUSINESS_NAME"],
            "hotel_phone": "9811028935",
            "hotel_address": "Airport, Kathmandu, Nepal",
            "hotel_email": "hotel@luxuryinn.np",
            "supported_currencies": SUPPORTED_CURRENCIES,
            "display_currency": selected,
        }

    return app


def register_error_handlers(app):
    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        if error.code and error.code >= 500:
            db.session.rollback()
            message = "Something went wrong on our side. Please try again later."
        else:
            message = error.description
        return (
            render_template(
                "errors/error.html",
                code=error.code,
                name=error.name,
                message=message,
            ),
            error.code,
        )


def register_security_headers(app, config_name):
    @app.after_request
    def add_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        if config_name == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000"
            )
        return response
