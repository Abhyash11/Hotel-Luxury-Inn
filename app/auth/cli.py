import click
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select

from ..extensions import db
from ..models.user import ROLE_ADMIN, User
from ..services.audit import record


def register_cli(app):
    @app.cli.command("create-admin")
    def create_admin():
        """Create the first owner/admin account (asks for details)."""
        existing = db.session.scalar(select(User).where(User.role == ROLE_ADMIN))
        if existing is not None:
            raise click.ClickException(
                "An admin account already exists, so nothing was created."
            )

        full_name = click.prompt("Full name").strip()
        email = click.prompt("Email").strip().lower()
        try:
            email = validate_email(email, check_deliverability=False).normalized
        except EmailNotValidError as error:
            raise click.ClickException("Invalid email: " + str(error))

        password = click.prompt(
            "Password (at least 10 characters)",
            hide_input=True,
            confirmation_prompt=True,
        )
        if len(password) < 10:
            raise click.ClickException("Password must be at least 10 characters.")
        if db.session.scalar(select(User.id).where(User.email == email)):
            raise click.ClickException("That email is already registered.")

        user = User(email=email.lower(), full_name=full_name, role=ROLE_ADMIN)
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        record("admin_created", user, "created from the command line")
        db.session.commit()
        click.echo("Admin account created for " + user.email)
