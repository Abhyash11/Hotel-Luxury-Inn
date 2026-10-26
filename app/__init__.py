import os

from flask import Flask, render_template
from werkzeug.exceptions import HTTPException

from .config import config_by_name
from .extensions import csrf, db, limiter, login_manager, migrate


def create_app(config_name=None):
    config_name = config_name or os.environ.get("APP_ENV", "development")
    if config_name not in config_by_name:
        raise RuntimeError("Unknown config name: " + str(config_name))

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_by_name[config_name])

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is missing. Add it to your .env file.")

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        # Temporary: no User table exists yet. Phase 4 replaces this.
        return None

    from . import models  # noqa: F401  (so migrations can see the tables)
    from .public import bp as public_bp

    app.register_blueprint(public_bp)

    register_error_handlers(app)
    register_security_headers(app, config_name)

    @app.context_processor
    def inject_business():
        return {"business_name": app.config["BUSINESS_NAME"]}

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

