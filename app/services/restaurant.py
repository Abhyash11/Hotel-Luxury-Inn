from ..extensions import db
from ..models.restaurant import (
    MenuItem,
    RestaurantOrder,
    RestaurantOrderItem,
    RestaurantTable,
)


class RestaurantOrderError(ValueError):
    """Raised when a restaurant order is invalid."""


TRANSITIONS = {
    "open": {"submitted", "cancelled"},
    "submitted": {"preparing", "cancelled"},
    "preparing": {"ready", "cancelled"},
    "ready": {"served", "cancelled"},
    "served": set(),
    "cancelled": set(),
}


def create_order(*, order_type, created_by_id, table_id=None, notes=None, reservation_id=None):
    if order_type not in ("dine_in", "takeaway", "room_service"):
        raise RestaurantOrderError("Invalid order type.")

    if order_type == "dine_in":
        table = db.session.get(RestaurantTable, table_id) if table_id else None
        if table is None or not table.active:
            raise RestaurantOrderError("An active table is required.")
    elif table_id is not None:
        raise RestaurantOrderError("Only dine-in orders may have a table.")

    if order_type == "room_service":
        from ..models.hotel import Reservation
        reservation = db.session.get(Reservation, reservation_id) if reservation_id else None
        if reservation is None or reservation.status != "checked_in" or reservation.room_id is None:
            raise RestaurantOrderError("Select a currently checked-in guest room.")
    elif reservation_id is not None:
        raise RestaurantOrderError("Only room-service orders can have a reservation.")

    order = RestaurantOrder(
        order_type=order_type,
        table_id=table_id,
        reservation_id=reservation_id,
        created_by_id=created_by_id,
        notes=notes,
        status="open",
        total_cents=0,
    )
    db.session.add(order)
    db.session.flush()
    return order


def add_order_item(*, order, menu_item_id, quantity):
    if order.status != "open":
        raise RestaurantOrderError("Only open orders can be edited.")

    if type(quantity) is not int or quantity < 1:
        raise RestaurantOrderError("Quantity must be a positive integer.")

    item = db.session.get(MenuItem, menu_item_id)
    if item is None or not item.active or not item.available:
        raise RestaurantOrderError("Menu item is not available.")

    if not item.category.active:
        raise RestaurantOrderError("Menu category is inactive.")

    line_total = item.price_cents * quantity

    order_item = RestaurantOrderItem(
        order=order,
        menu_item_id=item.id,
        item_name=item.name,
        quantity=quantity,
        unit_price_cents=item.price_cents,
        line_total_cents=line_total,
    )

    db.session.add(order_item)
    order.total_cents += line_total
    db.session.flush()

    return order_item


def change_order_status(*, order, new_status):
    if new_status not in TRANSITIONS.get(order.status, set()):
        raise RestaurantOrderError(
            f"Cannot change order from {order.status} to {new_status}."
        )

    if new_status == "submitted" and not order.items:
        raise RestaurantOrderError("Cannot submit an empty order.")

    order.status = new_status
    db.session.flush()
    return order
