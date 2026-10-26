import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.restaurant import MenuCategory, MenuItem


@pytest.fixture()
def category(app):
    category = MenuCategory(name="Snacks")
    db.session.add(category)
    db.session.commit()
    return category


def test_create_menu_item(category):
    item = MenuItem(
        category_id=category.id,
        name="Chicken Momo",
        description="Steamed chicken dumplings",
        price_cents=25000,
        preparation_minutes=15,
    )
    db.session.add(item)
    db.session.commit()

    saved = db.session.get(MenuItem, item.id)

    assert saved.name == "Chicken Momo"
    assert saved.price_cents == 25000
    assert saved.category.name == "Snacks"
    assert saved.active is True
    assert saved.available is True


def test_negative_price_rejected(category):
    db.session.add(
        MenuItem(category_id=category.id, name="Soup", price_cents=-100)
    )

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_duplicate_name_in_same_category_rejected(category):
    db.session.add(
        MenuItem(category_id=category.id, name="Momo", price_cents=20000)
    )
    db.session.commit()

    db.session.add(
        MenuItem(category_id=category.id, name="Momo", price_cents=25000)
    )

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_same_name_allowed_in_different_categories(category):
    other = MenuCategory(name="Dinner")
    db.session.add(other)
    db.session.commit()

    db.session.add_all([
        MenuItem(category_id=category.id, name="Soup", price_cents=15000),
        MenuItem(category_id=other.id, name="Soup", price_cents=18000),
    ])
    db.session.commit()

    assert db.session.query(MenuItem).filter_by(name="Soup").count() == 2


def test_invalid_preparation_time_rejected(category):
    db.session.add(
        MenuItem(
            category_id=category.id,
            name="Tea",
            price_cents=5000,
            preparation_minutes=-5,
        )
    )

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_menu_item_can_be_unavailable(category):
    item = MenuItem(
        category_id=category.id,
        name="Veg Momo",
        price_cents=20000,
        is_vegetarian=True,
        available=False,
    )
    db.session.add(item)
    db.session.commit()

    assert item.is_vegetarian is True
    assert item.available is False
