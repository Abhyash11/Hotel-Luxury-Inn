from ..extensions import db
from .base import TimestampMixin


class RestaurantTable(TimestampMixin, db.Model):
    """A physical table in the restaurant."""

    __tablename__ = "restaurant_tables"

    id = db.Column(db.Integer, primary_key=True)
    table_number = db.Column(db.String(20), nullable=False, unique=True)
    capacity = db.Column(db.Integer, nullable=False, default=2)
    active = db.Column(db.Boolean, nullable=False, default=True)
    notes = db.Column(db.String(255))

    __table_args__ = (
        db.CheckConstraint(
            "capacity >= 1",
            name="ck_restaurant_tables_capacity",
        ),
        db.CheckConstraint(
            "length(trim(table_number)) > 0",
            name="ck_restaurant_tables_number",
        ),
    )


class MenuCategory(TimestampMixin, db.Model):
    """A category used to organize restaurant menu items."""

    __tablename__ = "menu_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    description = db.Column(db.Text)
    display_order = db.Column(db.Integer, nullable=False, default=0)
    active = db.Column(db.Boolean, nullable=False, default=True)

    __table_args__ = (
        db.CheckConstraint(
            "display_order >= 0",
            name="ck_menu_categories_order",
        ),
        db.CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_menu_categories_name",
        ),
    )


class MenuItem(TimestampMixin, db.Model):
    """A food or drink item offered by the restaurant."""

    __tablename__ = "menu_items"

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("menu_categories.id"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    price_cents = db.Column(db.Integer, nullable=False)
    is_vegetarian = db.Column(db.Boolean, nullable=False, default=False)
    preparation_minutes = db.Column(db.Integer)
    active = db.Column(db.Boolean, nullable=False, default=True)
    available = db.Column(db.Boolean, nullable=False, default=True)

    category = db.relationship("MenuCategory", backref="items")

    __table_args__ = (
        db.CheckConstraint("price_cents >= 0", name="ck_menu_items_price"),
        db.CheckConstraint(
            "preparation_minutes IS NULL OR preparation_minutes >= 0",
            name="ck_menu_items_preparation",
        ),
        db.CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_menu_items_name",
        ),
        db.UniqueConstraint(
            "category_id", "name",
            name="uq_menu_items_category_name",
        ),
    )
