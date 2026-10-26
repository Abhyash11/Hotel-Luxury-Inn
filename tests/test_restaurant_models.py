import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.restaurant import MenuCategory, RestaurantTable


def test_restaurant_table_creation(app):
    table = RestaurantTable(table_number="T01", capacity=4)
    db.session.add(table)
    db.session.commit()

    saved = db.session.get(RestaurantTable, table.id)

    assert saved.table_number == "T01"
    assert saved.capacity == 4
    assert saved.active is True


def test_duplicate_table_number_rejected(app):
    db.session.add(RestaurantTable(table_number="T01", capacity=2))
    db.session.commit()

    db.session.add(RestaurantTable(table_number="T01", capacity=4))

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_invalid_table_capacity_rejected(app):
    db.session.add(RestaurantTable(table_number="T02", capacity=0))

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_menu_category_creation(app):
    category = MenuCategory(
        name="Breakfast",
        description="Morning meals",
        display_order=1,
    )
    db.session.add(category)
    db.session.commit()

    saved = db.session.get(MenuCategory, category.id)

    assert saved.name == "Breakfast"
    assert saved.display_order == 1
    assert saved.active is True


def test_duplicate_menu_category_rejected(app):
    db.session.add(MenuCategory(name="Beverages"))
    db.session.commit()

    db.session.add(MenuCategory(name="Beverages"))

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_negative_category_order_rejected(app):
    db.session.add(MenuCategory(name="Snacks", display_order=-1))

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()
