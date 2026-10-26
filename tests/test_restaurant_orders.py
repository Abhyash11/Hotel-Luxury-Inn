import pytest

from app.extensions import db
from app.models.restaurant import (
    MenuCategory,
    MenuItem,
    RestaurantOrder,
    RestaurantTable,
)
from app.services.restaurant import (
    RestaurantOrderError,
    add_order_item,
    change_order_status,
    create_order,
)


@pytest.fixture()
def setup_restaurant(app, make_user):
    staff = make_user()
    table = RestaurantTable(table_number="T01", capacity=4)
    category = MenuCategory(name="Food")
    db.session.add_all([table, category])
    db.session.flush()

    item = MenuItem(
        category_id=category.id,
        name="Chicken Momo",
        price_cents=25000,
    )
    db.session.add(item)
    db.session.commit()

    return staff, table, item


def test_create_dine_in_order(setup_restaurant):
    staff, table, _ = setup_restaurant

    order = create_order(
        order_type="dine_in",
        created_by_id=staff.id,
        table_id=table.id,
    )
    db.session.commit()

    assert order.status == "open"
    assert order.table_id == table.id
    assert order.total_cents == 0


def test_create_takeaway_order(setup_restaurant):
    staff, _, _ = setup_restaurant

    order = create_order(
        order_type="takeaway",
        created_by_id=staff.id,
    )
    db.session.commit()

    assert order.table_id is None


def test_dine_in_requires_table(setup_restaurant):
    staff, _, _ = setup_restaurant

    with pytest.raises(RestaurantOrderError):
        create_order(order_type="dine_in", created_by_id=staff.id)


def test_takeaway_rejects_table(setup_restaurant):
    staff, table, _ = setup_restaurant

    with pytest.raises(RestaurantOrderError):
        create_order(
            order_type="takeaway",
            created_by_id=staff.id,
            table_id=table.id,
        )


def test_add_items_and_calculate_total(setup_restaurant):
    staff, _, item = setup_restaurant
    order = create_order(order_type="takeaway", created_by_id=staff.id)

    line = add_order_item(
        order=order,
        menu_item_id=item.id,
        quantity=3,
    )
    db.session.commit()

    assert line.unit_price_cents == 25000
    assert line.line_total_cents == 75000
    assert order.total_cents == 75000


def test_price_snapshot_does_not_change(setup_restaurant):
    staff, _, item = setup_restaurant
    order = create_order(order_type="takeaway", created_by_id=staff.id)

    line = add_order_item(
        order=order,
        menu_item_id=item.id,
        quantity=2,
    )

    item.price_cents = 30000
    db.session.commit()

    assert line.unit_price_cents == 25000
    assert order.total_cents == 50000


def test_unavailable_item_rejected(setup_restaurant):
    staff, _, item = setup_restaurant
    item.available = False
    db.session.flush()

    order = create_order(order_type="takeaway", created_by_id=staff.id)

    with pytest.raises(RestaurantOrderError):
        add_order_item(order=order, menu_item_id=item.id, quantity=1)


def test_invalid_quantity_rejected(setup_restaurant):
    staff, _, item = setup_restaurant
    order = create_order(order_type="takeaway", created_by_id=staff.id)

    with pytest.raises(RestaurantOrderError):
        add_order_item(order=order, menu_item_id=item.id, quantity=0)


def test_status_transitions(setup_restaurant):
    staff, _, item = setup_restaurant
    order = create_order(order_type="takeaway", created_by_id=staff.id)

    add_order_item(order=order, menu_item_id=item.id, quantity=1)

    for status in ("submitted", "preparing", "ready", "served"):
        change_order_status(order=order, new_status=status)

    db.session.commit()
    assert order.status == "served"


def test_empty_order_cannot_be_submitted(setup_restaurant):
    staff, _, _ = setup_restaurant
    order = create_order(order_type="takeaway", created_by_id=staff.id)

    with pytest.raises(RestaurantOrderError):
        change_order_status(order=order, new_status="submitted")


def test_served_order_cannot_be_cancelled(setup_restaurant):
    staff, _, item = setup_restaurant
    order = create_order(order_type="takeaway", created_by_id=staff.id)

    add_order_item(order=order, menu_item_id=item.id, quantity=1)

    for status in ("submitted", "preparing", "ready", "served"):
        change_order_status(order=order, new_status=status)

    with pytest.raises(RestaurantOrderError):
        change_order_status(order=order, new_status="cancelled")


def test_items_cannot_be_added_after_submission(setup_restaurant):
    staff, _, item = setup_restaurant
    order = create_order(order_type="takeaway", created_by_id=staff.id)

    add_order_item(order=order, menu_item_id=item.id, quantity=1)
    change_order_status(order=order, new_status="submitted")

    with pytest.raises(RestaurantOrderError):
        add_order_item(order=order, menu_item_id=item.id, quantity=1)
