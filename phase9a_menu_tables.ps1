$ErrorActionPreference = 'Stop'
if (-not (Test-Path 'app/admin/restaurant.py')) { throw 'Run from the hotel_restaurant project folder.' }
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$backup = Join-Path 'backups' "phase9a_menu_tables_$stamp"
New-Item -ItemType Directory -Force -Path $backup | Out-Null
Copy-Item 'app/admin/restaurant.py' "$backup/restaurant.py"
if (Test-Path 'instance/app.db') { Copy-Item 'instance/app.db' "$backup/app.db" }
@'
from pathlib import Path
p = Path('app/admin/restaurant.py')
s = p.read_text(encoding='utf-8')
if 'def restaurant_setup(' in s:
    raise SystemExit('Restaurant setup route already exists; no changes made.')
anchor = 'from ..models.restaurant import MenuItem, RestaurantOrder, RestaurantTable'
if s.count(anchor) != 1:
    raise SystemExit('Expected model import not found; no changes made.')
s = s.replace(anchor, 'from ..models.restaurant import MenuCategory, MenuItem, RestaurantOrder, RestaurantTable')
s += '''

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
'''
p.write_text(s, encoding='utf-8')
Path('app/templates/admin/restaurant').mkdir(parents=True, exist_ok=True)
t = Path('app/templates/admin/restaurant/setup.html')
if t.exists():
    raise SystemExit('setup.html already exists; inspect before overwriting.')
t.write_text('''{% extends "base.html" %}
{% block content %}
<div class="container py-4">
  <h1>Restaurant Setup</h1>
  <p>Manage dining tables, food categories and menu prices in NPR.</p>
  <p><a href="{{ url_for('admin.restaurant_order_new') }}">Create Restaurant Order</a></p>
  <div class="row g-4">
    <div class="col-md-4"><h2 class="h5">Add Dining Table</h2>
      <form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token() }}"><input type="hidden" name="kind" value="table">
        <label class="form-label">Table number<input class="form-control" name="table_number" maxlength="20" required></label>
        <label class="form-label">Seats<input class="form-control" type="number" name="capacity" min="1" max="100" value="2" required></label>
        <button class="btn btn-primary">Add Table</button></form>
      <ul class="mt-3">{% for table in tables %}<li>Table {{ table.table_number }} ({{ table.capacity }} seats)</li>{% endfor %}</ul>
    </div>
    <div class="col-md-4"><h2 class="h5">Add Menu Category</h2>
      <form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token() }}"><input type="hidden" name="kind" value="category">
        <label class="form-label">Category name<input class="form-control" name="name" maxlength="80" placeholder="e.g. Breakfast" required></label>
        <button class="btn btn-primary">Add Category</button></form>
      <ul class="mt-3">{% for category in categories %}<li>{{ category.name }}</li>{% endfor %}</ul>
    </div>
    <div class="col-md-4"><h2 class="h5">Add Food or Drink</h2>
      <form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token() }}"><input type="hidden" name="kind" value="item">
        <label class="form-label">Category<select class="form-select" name="category_id" required>{% for category in categories if category.active %}<option value="{{ category.id }}">{{ category.name }}</option>{% endfor %}</select></label>
        <label class="form-label">Item name<input class="form-control" name="name" maxlength="120" required></label>
        <label class="form-label">Price (NPR)<input class="form-control" type="number" name="price" min="0" max="1000000" step="0.01" required></label>
        <button class="btn btn-primary" {% if not categories %}disabled{% endif %}>Add Item</button></form>
      <ul class="mt-3">{% for item in items %}<li>{{ item.name }} — NPR {{ '%.2f'|format(item.price_cents / 100) }}</li>{% endfor %}</ul>
    </div>
  </div>
</div>
{% endblock %}
''', encoding='utf-8')
print('Restaurant setup page installed. No database records changed.')
'@ | python -
if ($LASTEXITCODE -ne 0) { throw 'Installation stopped. Check the output.' }
python -m compileall -q app/admin/restaurant.py
if ($LASTEXITCODE -ne 0) { throw 'Python compile check failed.' }
python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Tests failed; restore from backup before using.' }
Write-Host "Phase 9A installed. Backup: $backup" -ForegroundColor Green
Write-Host 'Open /admin/restaurant/setup as admin or manager.' -ForegroundColor Green
