from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from . import bp
from ..auth.decorators import roles_required
from ..extensions import db
from ..models.restaurant import MenuItem, RestaurantOrder, RestaurantTable
from ..services.restaurant import (
    RestaurantOrderError,
    add_order_item,
    change_order_status,
    create_order,
)


RESTAURANT_ROLES = ("admin", "manager", "restaurant_staff")
KITCHEN_ROLES = RESTAURANT_ROLES + ("kitchen_staff",)


@bp.get("/restaurant/orders")
@roles_required(*KITCHEN_ROLES)
def restaurant_orders():
    orders = RestaurantOrder.query.order_by(
        RestaurantOrder.created_at.desc(),
        RestaurantOrder.id.desc(),
    ).limit(100).all()
    return render_template(
        "admin/restaurant/orders.html",
        orders=orders,
        can_manage=current_user.role in RESTAURANT_ROLES,
    )


@bp.route("/restaurant/orders/new", methods=["GET", "POST"])
@roles_required(*RESTAURANT_ROLES)
def restaurant_order_new():
    tables = RestaurantTable.query.filter_by(active=True).order_by(
        RestaurantTable.table_number
    ).all()

    if request.method == "POST":
        order_type = request.form.get("order_type", "")
        table_raw = request.form.get("table_id", "").strip()

        try:
            table_id = int(table_raw) if table_raw else None
            order = create_order(
                order_type=order_type,
                table_id=table_id,
                created_by_id=current_user.id,
                notes=request.form.get("notes", "").strip() or None,
            )
            db.session.commit()
            flash("Restaurant order created.", "success")
            return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))
        except (ValueError, RestaurantOrderError) as exc:
            db.session.rollback()
            flash(str(exc), "danger")

    return render_template("admin/restaurant/new.html", tables=tables)


@bp.get("/restaurant/orders/<int:order_id>")
@roles_required(*KITCHEN_ROLES)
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
        can_manage=current_user.role in RESTAURANT_ROLES,
        can_kitchen=current_user.role in KITCHEN_ROLES,
    )


@bp.post("/restaurant/orders/<int:order_id>/items")
@roles_required(*RESTAURANT_ROLES)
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
@roles_required(*KITCHEN_ROLES)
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
