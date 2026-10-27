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


class RestaurantOrder(TimestampMixin, db.Model):
    """A dine-in, takeaway, or room-service restaurant order."""

    __tablename__ = "restaurant_orders"

    STATUS_OPEN = "open"
    STATUS_SUBMITTED = "submitted"
    STATUS_PREPARING = "preparing"
    STATUS_READY = "ready"
    STATUS_SERVED = "served"
    STATUS_CANCELLED = "cancelled"

    id = db.Column(db.Integer, primary_key=True)
    order_type = db.Column(db.String(20), nullable=False)
    table_id = db.Column(
        db.Integer,
        db.ForeignKey("restaurant_tables.id"),
        nullable=True,
        index=True,
    )
    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id"), nullable=True, index=True)
    reservation = db.relationship("Reservation")
    created_by_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
    )
    status = db.Column(
        db.String(20),
        nullable=False,
        default=STATUS_OPEN,
    )
    notes = db.Column(db.Text)
    total_cents = db.Column(db.Integer, nullable=False, default=0)

    table = db.relationship("RestaurantTable")
    created_by = db.relationship("User")
    items = db.relationship(
        "RestaurantOrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        db.CheckConstraint(
            "order_type IN ('dine_in', 'takeaway', 'room_service')",
            name="ck_restaurant_orders_type",
        ),
        db.CheckConstraint(
            "status IN ('open', 'submitted', 'preparing', "
            "'ready', 'served', 'cancelled')",
            name="ck_restaurant_orders_status",
        ),
        db.CheckConstraint(
            "(order_type = 'dine_in' AND table_id IS NOT NULL) OR "
            "(order_type IN ('takeaway', 'room_service') AND table_id IS NULL)",
            name="ck_restaurant_orders_table",
        ),
        db.CheckConstraint(
            "total_cents >= 0",
            name="ck_restaurant_orders_total",
        ),
    )


class RestaurantOrderItem(TimestampMixin, db.Model):
    """An ordered menu item with its original price preserved."""

    __tablename__ = "restaurant_order_items"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer,
        db.ForeignKey("restaurant_orders.id"),
        nullable=False,
        index=True,
    )
    menu_item_id = db.Column(
        db.Integer,
        db.ForeignKey("menu_items.id"),
        nullable=False,
    )
    item_name = db.Column(db.String(120), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price_cents = db.Column(db.Integer, nullable=False)
    line_total_cents = db.Column(db.Integer, nullable=False)

    order = db.relationship("RestaurantOrder", back_populates="items")
    menu_item = db.relationship("MenuItem")

    __table_args__ = (
        db.CheckConstraint(
            "quantity >= 1",
            name="ck_restaurant_order_items_quantity",
        ),
        db.CheckConstraint(
            "unit_price_cents >= 0",
            name="ck_restaurant_order_items_price",
        ),
        db.CheckConstraint(
            "line_total_cents = quantity * unit_price_cents",
            name="ck_restaurant_order_items_total",
        ),
    )


class RestaurantRoomCharge(TimestampMixin, db.Model):
    """One posted restaurant charge on a guest reservation, not a room-rate payment."""
    __tablename__ = "restaurant_room_charges"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("restaurant_orders.id"), nullable=False, unique=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id"), nullable=False, index=True)
    amount_cents = db.Column(db.Integer, nullable=False)
    posted_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    order = db.relationship("RestaurantOrder", backref=db.backref("room_charge", uselist=False))
    reservation = db.relationship("Reservation")
    __table_args__ = (db.CheckConstraint("amount_cents >= 0", name="ck_room_charge_amount"),)
