from flask_wtf import FlaskForm
from sqlalchemy import func, select
from wtforms import (
    DateField,
    DecimalField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from ..extensions import db
from ..models.hotel import Room, RoomType


class RoomTypeForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired(), Length(max=80)])
    description = TextAreaField(
        "Description", validators=[Optional(), Length(max=2000)]
    )
    amenities = TextAreaField(
        "Amenities (one per line)", validators=[Optional(), Length(max=2000)]
    )
    base_rate = DecimalField(
        "Standard nightly rate",
        places=2,
        validators=[InputRequired(), NumberRange(min=0, max=1000000)],
    )
    max_adults = IntegerField(
        "Maximum adults", validators=[InputRequired(), NumberRange(min=1, max=10)]
    )
    max_guests = IntegerField(
        "Maximum guests (adults + children)",
        validators=[InputRequired(), NumberRange(min=1, max=20)],
    )
    submit = SubmitField("Save")

    def __init__(self, *args, editing_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.editing_id = editing_id

    def validate_name(self, field):
        found = db.session.scalar(
            select(RoomType.id).where(
                func.lower(RoomType.name) == field.data.strip().lower()
            )
        )
        if found and found != self.editing_id:
            raise ValidationError("A room type with this name already exists.")

    def validate_max_guests(self, field):
        adults = self.max_adults.data
        if adults is not None and field.data is not None and field.data < adults:
            raise ValidationError("Guests cannot be fewer than adults.")


class RoomForm(FlaskForm):
    room_number = StringField(
        "Room number", validators=[DataRequired(), Length(max=10)]
    )
    floor = IntegerField(
        "Floor (optional)", validators=[Optional(), NumberRange(min=-5, max=200)]
    )
    room_type_id = SelectField("Room type", coerce=int)
    notes = StringField("Notes (optional)", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Save")

    def __init__(self, *args, editing_id=None, keep_type_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.editing_id = editing_id
        types = db.session.scalars(
            select(RoomType)
            .where((RoomType.active.is_(True)) | (RoomType.id == keep_type_id))
            .order_by(RoomType.name)
        ).all()
        self.room_type_id.choices = [
            (t.id, t.name + ("" if t.active else " (inactive)")) for t in types
        ]

    def validate_room_number(self, field):
        found = db.session.scalar(
            select(Room.id).where(
                func.lower(Room.room_number) == field.data.strip().lower()
            )
        )
        if found and found != self.editing_id:
            raise ValidationError("This room number is already used.")


class RatePeriodForm(FlaskForm):
    name = StringField("Name (e.g. Festival week)", validators=[DataRequired(), Length(max=80)])
    start_date = DateField("First night", validators=[DataRequired()])
    end_date = DateField(
        "End date (this night is NOT included)", validators=[DataRequired()]
    )
    nightly_rate = DecimalField(
        "Nightly rate",
        places=2,
        validators=[InputRequired(), NumberRange(min=0, max=1000000)],
    )
    submit = SubmitField("Add seasonal price")

    def validate_end_date(self, field):
        start = self.start_date.data
        if start and field.data and field.data <= start:
            raise ValidationError("End date must be after the first night.")


class BlockForm(FlaskForm):
    room_id = SelectField("Room", coerce=int)
    start_date = DateField("First blocked night", validators=[DataRequired()])
    end_date = DateField(
        "End date (this night is NOT blocked)", validators=[DataRequired()]
    )
    reason = StringField("Reason", validators=[DataRequired(), Length(max=255)])
    submit = SubmitField("Block room")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        rooms = db.session.scalars(
            select(Room).where(Room.active.is_(True)).order_by(Room.room_number)
        ).all()
        self.room_id.choices = [(r.id, "Room " + r.room_number) for r in rooms]

    def validate_end_date(self, field):
        start = self.start_date.data
        if start and field.data and field.data <= start:
            raise ValidationError("End date must be after the first blocked night.")
