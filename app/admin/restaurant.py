from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from . import bp
from ..auth.decorators import roles_required, permission_required
from ..services.permissions import allowed
from ..extensions import db
from ..models.hotel import Reservation
from ..models.restaurant import MenuCategory, MenuItem, RestaurantOrder, RestaurantTable
from ..services.restaurant import (
    RestaurantOrderError,
    add_order_item,
    change_order_status,
    create_order,
)


RESTAURANT_ROLES = ("admin", "manager", "restaurant_staff")
KITCHEN_ROLES = RESTAURANT_ROLES + ("kitchen_staff",)


@bp.get("/restaurant/orders")
@permission_required("restaurant_view")
def restaurant_orders():
    orders = RestaurantOrder.query.order_by(
        RestaurantOrder.created_at.desc(),
        RestaurantOrder.id.desc(),
    ).limit(100).all()
    return render_template(
        "admin/restaurant/orders.html",
        orders=orders,
        can_manage=allowed(current_user, "restaurant_create"),
    )


@bp.route("/restaurant/orders/new", methods=["GET", "POST"])
@permission_required("restaurant_create")
def restaurant_order_new():
    tables = RestaurantTable.query.filter_by(active=True).order_by(
        RestaurantTable.table_number
    ).all()

    occupied = Reservation.query.filter_by(status="checked_in").filter(Reservation.room_id.isnot(None)).order_by(Reservation.room_id).all()

    if request.method == "POST":
        order_type = request.form.get("order_type", "")
        table_raw = request.form.get("table_id", "").strip()

        try:
            table_id = int(table_raw) if table_raw else None
            reservation_raw = request.form.get("reservation_id", "").strip()
            reservation_id = int(reservation_raw) if reservation_raw else None
            order = create_order(
                order_type=order_type,
                table_id=table_id,
                reservation_id=reservation_id,
                created_by_id=current_user.id,
                notes=request.form.get("notes", "").strip() or None,
            )
            db.session.commit()
            flash("Restaurant order created.", "success")
            return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))
        except (ValueError, RestaurantOrderError) as exc:
            db.session.rollback()
            flash(str(exc), "danger")

    return render_template("admin/restaurant/new.html", tables=tables, occupied=occupied)


@bp.get("/restaurant/orders/<int:order_id>")
@permission_required("restaurant_view")
def restaurant_order_detail(order_id):
    order = db.get_or_404(RestaurantOrder, order_id)
    menu_items = MenuItem.query.filter_by(
        active=True, available=True
    ).order_by(MenuItem.name).all()

    menu_items = [item for item in menu_items if item.category.active]

    return render_template(
        "admin/restaurant/detail.html",
        order=order,
        menu_items=menu_items,
        can_manage=allowed(current_user, "restaurant_create"),
        can_kitchen=allowed(current_user, "restaurant_view"),
    )


@bp.post("/restaurant/orders/<int:order_id>/items")
@permission_required("restaurant_create")
def restaurant_order_add_item(order_id):
    order = db.get_or_404(RestaurantOrder, order_id)

    try:
        menu_item_id = int(request.form.get("menu_item_id", ""))
        quantity = int(request.form.get("quantity", ""))
        add_order_item(
            order=order,
            menu_item_id=menu_item_id,
            quantity=quantity,
        )
        db.session.commit()
        flash("Item added.", "success")
    except (ValueError, RestaurantOrderError) as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))


@bp.post("/restaurant/orders/<int:order_id>/status")
@permission_required("restaurant_view")
def restaurant_order_status(order_id):
    order = db.get_or_404(RestaurantOrder, order_id)
    new_status = request.form.get("status", "")

    allowed_by_role = {
        "admin": {"submitted", "preparing", "ready", "served", "cancelled"},
        "manager": {"submitted", "preparing", "ready", "served", "cancelled"},
        "restaurant_staff": {"submitted", "served", "cancelled"},
        "kitchen_staff": {"preparing", "ready"},
    }

    if new_status not in allowed_by_role.get(current_user.role, set()):
        abort(403)

    try:
        change_order_status(order=order, new_status=new_status)
        db.session.commit()
        flash("Order status updated.", "success")
    except RestaurantOrderError as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))


@bp.route("/restaurant/setup", methods=["GET", "POST"])
@roles_required("admin", "manager")
def restaurant_setup():
    """Manage restaurant tables and menu without touching existing orders."""
    if request.method == "POST":
        kind = request.form.get("kind", "")
        try:
            if kind == "table":
                number = request.form.get("table_number", "").strip()
                capacity = int(request.form.get("capacity", "2"))
                if not number or len(number) > 20 or capacity < 1 or capacity > 100:
                    raise ValueError("Enter a table number (max 20 characters) and capacity from 1 to 100.")
                if RestaurantTable.query.filter_by(table_number=number).first():
                    raise ValueError("That table number already exists.")
                db.session.add(RestaurantTable(table_number=number, capacity=capacity, active=True))
            elif kind == "category":
                name = request.form.get("name", "").strip()
                if not name or len(name) > 80:
                    raise ValueError("Category name must be 1 to 80 characters.")
                if MenuCategory.query.filter_by(name=name).first():
                    raise ValueError("That category already exists.")
                db.session.add(MenuCategory(name=name, active=True))
            elif kind == "item":
                from decimal import Decimal, InvalidOperation
                category_id = int(request.form.get("category_id", ""))
                category = db.session.get(MenuCategory, category_id)
                name = request.form.get("name", "").strip()
                if category is None or not category.active:
                    raise ValueError("Select an active category.")
                if not name or len(name) > 120:
                    raise ValueError("Item name must be 1 to 120 characters.")
                try:
                    amount = Decimal(request.form.get("price", ""))
                except InvalidOperation:
                    raise ValueError("Enter a valid price in NPR.")
                if not amount.is_finite() or amount < 0 or amount > 1000000 or amount.as_tuple().exponent < -2:
                    raise ValueError("Price must be between NPR 0 and 1,000,000, with up to two decimals.")
                db.session.add(MenuItem(category_id=category_id, name=name,
                                        price_cents=int(amount * 100), active=True, available=True))
            else:
                abort(400)
            db.session.commit()
            flash("Restaurant setup saved.", "success")
            return redirect(url_for("admin.restaurant_setup"))
        except (ValueError, TypeError) as exc:
            db.session.rollback()
            flash(str(exc), "danger")
        except Exception:
            db.session.rollback()
            raise
    return render_template("admin/restaurant/setup.html",
                           tables=RestaurantTable.query.order_by(RestaurantTable.table_number).all(),
                           categories=MenuCategory.query.order_by(MenuCategory.name).all(),
                           items=MenuItem.query.order_by(MenuItem.name).all())
