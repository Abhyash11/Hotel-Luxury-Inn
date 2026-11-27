from flask_wtf import FlaskForm
from sqlalchemy import select
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    Optional,
    ValidationError,
)

from ..extensions import db
from ..models.user import User


class RegisterForm(FlaskForm):
    full_name = StringField(
        "Full name", validators=[DataRequired(), Length(max=120)]
    )
    email = StringField(
        "Email", validators=[DataRequired(), Email(), Length(max=254)]
    )
    phone = StringField("Phone (optional)", validators=[Optional(), Length(max=30)])
    password = PasswordField(
        "Password (at least 10 characters)",
        validators=[DataRequired(), Length(min=10, max=128)],
    )
    confirm = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create account")

    def validate_email(self, field):
        email = field.data.strip().lower()
        exists = db.session.scalar(select(User.id).where(User.email == email))
        if exists:
            raise ValidationError("An account with this email already exists.")


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Length(max=254)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("Log in")


class ForgotPasswordForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=254)])
    submit = SubmitField("Send reset link")


class ResetPasswordForm(FlaskForm):
    password = PasswordField("New password", validators=[DataRequired(), Length(min=10, max=128)])
    confirm = PasswordField("Confirm password", validators=[DataRequired(), EqualTo("password")])
    submit = SubmitField("Reset password")
