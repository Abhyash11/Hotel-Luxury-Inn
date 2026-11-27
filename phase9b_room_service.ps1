$ErrorActionPreference = 'Stop'
if (!(Test-Path 'app/models/restaurant.py') -or !(Test-Path 'migrations/versions')) { throw 'Run this script from the hotel_restaurant project root.' }
@'
from pathlib import Path
from datetime import datetime
import shutil, sqlite3, sys

root = Path.cwd()
files = [Path(x) for x in ('app/models/restaurant.py','app/services/restaurant.py','app/admin/restaurant.py','app/admin/restaurant_billing.py','app/templates/admin/restaurant/new.html','app/templates/admin/restaurant/detail.html')]
for f in files:
    if not f.is_file(): raise SystemExit(f'Missing {f}; no changes made')
model,service,route,billing,new,detail = [p.read_text(encoding='utf-8-sig') for p in files]
checks = [
 (model, '"order_type IN (\'dine_in\', \'takeaway\')"'),
 (model, '"(order_type = \'takeaway\' AND table_id IS NULL)"'),
 (service, 'def create_order(*, order_type, created_by_id, table_id=None, notes=None):'),
 (route, 'return render_template("admin/restaurant/new.html", tables=tables)'),
 (new, '<option value="takeaway">Takeaway</option>'),
 (detail, '<p><strong>Table:</strong> {{ order.table.table_number if order.table else \'Takeaway\' }}</p>'),
 (billing, 'FRONT_DESK = ("admin", "manager", "receptionist")'),
]
for content, needle in checks:
    if needle not in content: raise SystemExit(f'Preflight mismatch: {needle}; no changes made')
revision='a9b20261027r1'
migration = Path('migrations/versions')/(revision+'_room_service.py')
if migration.exists() or 'reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id")' in model:
    raise SystemExit('Phase 9B appears installed; no changes made')
backup = Path('backups')/('phase9b_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for p in files:
    target=backup/p
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(p,target)
# SQLite online backup, not a raw copy of a possibly open database.
from app import create_app
from app.extensions import db
app=create_app()
with app.app_context():
    db_path = db.engine.url.database
    if db.engine.dialect.name != 'sqlite' or not db_path or db_path == ':memory:':
        raise SystemExit('Expected a file-based SQLite database. No code changes made.')
    with sqlite3.connect(db_path) as src, sqlite3.connect(backup/'app.db') as dest:
        src.backup(dest)
        integrity=dest.execute('PRAGMA integrity_check').fetchone()[0]
        if integrity != 'ok': raise SystemExit('Backup integrity failed. No code changes made.')
    current=sqlite3.connect(db_path).execute('SELECT version_num FROM alembic_version').fetchone()[0]
    if current != '7fb9f3365359': raise SystemExit(f'Unexpected migration revision {current}; no code changes made')

model=model.replace('"""A dine-in or takeaway restaurant order."""','"""A dine-in, takeaway, or room-service restaurant order."""')
model=model.replace('    created_by_id = db.Column(\n', '    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id"), nullable=True, index=True)\n    reservation = db.relationship("Reservation")\n    created_by_id = db.Column(\n',1)
model=model.replace('"order_type IN (\'dine_in\', \'takeaway\')"','"order_type IN (\'dine_in\', \'takeaway\', \'room_service\')"')
model=model.replace('"(order_type = \'takeaway\' AND table_id IS NULL)"','"(order_type IN (\'takeaway\', \'room_service\') AND table_id IS NULL)"')
model += '''\n\nclass RestaurantRoomCharge(TimestampMixin, db.Model):\n    """One posted restaurant charge on a guest reservation, not a room-rate payment."""\n    __tablename__ = "restaurant_room_charges"\n    id = db.Column(db.Integer, primary_key=True)\n    order_id = db.Column(db.Integer, db.ForeignKey("restaurant_orders.id"), nullable=False, unique=True)\n    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id"), nullable=False, index=True)\n    amount_cents = db.Column(db.Integer, nullable=False)\n    posted_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)\n    order = db.relationship("RestaurantOrder", backref=db.backref("room_charge", uselist=False))\n    reservation = db.relationship("Reservation")\n    __table_args__ = (db.CheckConstraint("amount_cents >= 0", name="ck_room_charge_amount"),)\n'''
service=service.replace('    RestaurantTable,\n','    RestaurantTable,\n')
service=service.replace('def create_order(*, order_type, created_by_id, table_id=None, notes=None):','def create_order(*, order_type, created_by_id, table_id=None, notes=None, reservation_id=None):')
service=service.replace('if order_type not in ("dine_in", "takeaway"):', 'if order_type not in ("dine_in", "takeaway", "room_service"):')
service=service.replace('    elif table_id is not None:\n        raise RestaurantOrderError("Takeaway orders cannot have a table.")','''    elif table_id is not None:\n        raise RestaurantOrderError("Only dine-in orders may have a table.")\n\n    if order_type == "room_service":\n        from ..models.hotel import Reservation\n        reservation = db.session.get(Reservation, reservation_id) if reservation_id else None\n        if reservation is None or reservation.status != "checked_in" or reservation.room_id is None:\n            raise RestaurantOrderError("Select a currently checked-in guest room.")\n    elif reservation_id is not None:\n        raise RestaurantOrderError("Only room-service orders can have a reservation.")''')
service=service.replace('        table_id=table_id,\n','        table_id=table_id,\n        reservation_id=reservation_id,\n',1)
route=route.replace('from ..models.restaurant import MenuItem, RestaurantOrder, RestaurantTable','from ..models.restaurant import MenuItem, RestaurantOrder, RestaurantTable\nfrom ..models.hotel import Reservation')
route=route.replace('    if request.method == "POST":\n        order_type = request.form.get("order_type", "")','''    occupied = Reservation.query.filter_by(status="checked_in").filter(Reservation.room_id.isnot(None)).order_by(Reservation.room_id).all()\n\n    if request.method == "POST":\n        order_type = request.form.get("order_type", "")''',1)
route=route.replace('            table_id = int(table_raw) if table_raw else None\n            order = create_order(','''            table_id = int(table_raw) if table_raw else None\n            reservation_raw = request.form.get("reservation_id", "").strip()\n            reservation_id = int(reservation_raw) if reservation_raw else None\n            order = create_order(''',1)
route=route.replace('                table_id=table_id,\n                created_by_id=', '                table_id=table_id,\n                reservation_id=reservation_id,\n                created_by_id=',1)
route=route.replace('return render_template("admin/restaurant/new.html", tables=tables)','return render_template("admin/restaurant/new.html", tables=tables, occupied=occupied)')
new=new.replace('<option value="takeaway">Takeaway</option>','<option value="takeaway">Takeaway</option>\n        <option value="room_service">Room Service</option>')
new=new.replace('    <p>\n      <label for="notes">Notes</label>','''    <p id="room_service_field">\n      <label for="reservation_id">Occupied room (room service only)</label>\n      <select id="reservation_id" name="reservation_id">\n        <option value="">Select an occupied room</option>\n        {% for reservation in occupied %}\n        <option value="{{ reservation.id }}">Room {{ reservation.room.room_number }} — {{ reservation.reference }}</option>\n        {% endfor %}\n      </select>\n    </p>\n    <p>\n      <label for="notes">Notes</label>''')
new=new.replace('  </form>','''  </form>\n  <script>\n  (function () {\n    const type = document.getElementById('order_type');\n    const table = document.getElementById('table_id');\n    const room = document.getElementById('reservation_id');\n    const roomField = document.getElementById('room_service_field');\n    function update() {\n      const dineIn = type.value === 'dine_in';\n      const roomService = type.value === 'room_service';\n      table.disabled = !dineIn; table.required = dineIn;\n      room.disabled = !roomService; room.required = roomService;\n      roomField.hidden = !roomService;\n    }\n    type.addEventListener('change', update); update();\n  })();\n  </script>''',1)
detail=detail.replace("{{ order.table.table_number if order.table else 'Takeaway' }}", "{{ order.table.table_number if order.table else ('Room service' if order.order_type == 'room_service' else 'Takeaway') }}")
detail=detail.replace('    9: ', '    9: ') if False else detail
detail=detail.replace('  <p><strong>Status:</strong> {{ order.status.title() }}</p>','''  {% if order.reservation %}\n  <p><strong>Guest room:</strong> {{ order.reservation.room.room_number }} (reservation {{ order.reservation.reference }})</p>\n  {% endif %}\n  <p><strong>Status:</strong> {{ order.status.title() }}</p>''')
detail=detail.replace('  {% if order.payment %}', '''  {% if order.room_charge %}\n  <p><strong>Charged to room:</strong> NPR {{ '%.2f'|format(order.room_charge.amount_cents / 100) }} — to be settled at checkout.</p>\n  {% elif order.payment %}''')
detail=detail.replace("  {% elif order.status == 'served' %}",'''  {% elif order.status == 'served' %}\n  {% if order.order_type == 'room_service' and order.reservation.status == 'checked_in' %}\n  <form method="post" action="{{ url_for('admin.restaurant_charge_to_room', order_id=order.id) }}">\n    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">\n    <button type="submit" class="btn btn-warning" onclick="return confirm('Charge this restaurant bill to the guest room?')">Charge to Room</button>\n  </form>\n  {% endif %}''',1)
billing=billing.replace('from ..models.restaurant import RestaurantOrder','from ..models.restaurant import RestaurantOrder, RestaurantRoomCharge')
billing=billing.replace('    if order.payment:\n        return redirect(url_for("admin.restaurant_cash_receipt", order_id=order.id))','''    if order.room_charge:\n        flash("This bill has already been charged to the guest room.", "warning")\n        return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))\n    if order.payment:\n        return redirect(url_for("admin.restaurant_cash_receipt", order_id=order.id))''',1)
billing += '''\n\n@bp.post("/restaurant/orders/<int:order_id>/charge-to-room")\n@roles_required(*CASHIER)\ndef restaurant_charge_to_room(order_id):\n    order = db.get_or_404(RestaurantOrder, order_id)\n    if (order.order_type != "room_service" or order.reservation is None\n            or order.reservation.status != "checked_in" or order.status != "served"\n            or order.payment is not None or order.room_charge is not None):\n        flash("Cannot charge this order to a room. Check guest status and payment.", "danger")\n        return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))\n    charge = RestaurantRoomCharge(order_id=order.id, reservation_id=order.reservation_id,\n                                  amount_cents=order.total_cents, posted_by_id=current_user.id)\n    try:\n        db.session.add(charge)\n        db.session.commit()\n        flash("Restaurant bill charged to guest room. Payment is still outstanding.", "success")\n    except Exception:\n        db.session.rollback()\n        flash("Room charge could not be posted. No payment was recorded.", "danger")\n    return redirect(url_for("admin.restaurant_order_detail", order_id=order.id))\n'''
migration_text='''"""Add room-service restaurant orders and guest room charges.\n\nRevision ID: a9b20261027r1\nRevises: 7fb9f3365359\n"""\nfrom alembic import op\nimport sqlalchemy as sa\n\nrevision = "a9b20261027r1"\ndown_revision = "7fb9f3365359"\nbranch_labels = None\ndepends_on = None\n\ndef upgrade():\n    with op.batch_alter_table("restaurant_orders", recreate="always") as batch:\n        batch.drop_constraint("ck_restaurant_orders_type", type_="check")\n        batch.drop_constraint("ck_restaurant_orders_table", type_="check")\n        batch.add_column(sa.Column("reservation_id", sa.Integer(), nullable=True))\n        batch.create_foreign_key("fk_restaurant_orders_reservation", "reservations", ["reservation_id"], ["id"])\n        batch.create_check_constraint("ck_restaurant_orders_type", "order_type IN ('dine_in', 'takeaway', 'room_service')")\n        batch.create_check_constraint("ck_restaurant_orders_table", "(order_type = 'dine_in' AND table_id IS NOT NULL) OR (order_type IN ('takeaway', 'room_service') AND table_id IS NULL)")\n        batch.create_index("ix_restaurant_orders_reservation_id", ["reservation_id"])\n    op.create_table("restaurant_room_charges",\n        sa.Column("id", sa.Integer(), primary_key=True),\n        sa.Column("order_id", sa.Integer(), sa.ForeignKey("restaurant_orders.id"), nullable=False, unique=True),\n        sa.Column("reservation_id", sa.Integer(), sa.ForeignKey("reservations.id"), nullable=False),\n        sa.Column("amount_cents", sa.Integer(), nullable=False),\n        sa.Column("posted_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),\n        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),\n        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),\n        sa.CheckConstraint("amount_cents >= 0", name="ck_room_charge_amount"),\n    )\n    op.create_index("ix_restaurant_room_charges_reservation_id", "restaurant_room_charges", ["reservation_id"])\n\ndef downgrade():\n    op.drop_index("ix_restaurant_room_charges_reservation_id", table_name="restaurant_room_charges")\n    op.drop_table("restaurant_room_charges")\n    with op.batch_alter_table("restaurant_orders", recreate="always") as batch:\n        batch.drop_constraint("ck_restaurant_orders_type", type_="check")\n        batch.drop_constraint("ck_restaurant_orders_table", type_="check")\n        batch.drop_index("ix_restaurant_orders_reservation_id")\n        batch.drop_constraint("fk_restaurant_orders_reservation", type_="foreignkey")\n        batch.drop_column("reservation_id")\n        batch.create_check_constraint("ck_restaurant_orders_type", "order_type IN ('dine_in', 'takeaway')")\n        batch.create_check_constraint("ck_restaurant_orders_table", "(order_type = 'dine_in' AND table_id IS NOT NULL) OR (order_type = 'takeaway' AND table_id IS NULL)")\n'''
for p,content in zip(files,(model,service,route,billing,new,detail)):
    p.write_text(content,encoding='utf-8')
migration.write_text(migration_text,encoding='utf-8')
print('PHASE 9B CODE PREPARED. Backup:',backup)
print('No database schema changed yet. Run tests, then flask db upgrade.')
'@ | python -
if ($LASTEXITCODE -ne 0) { throw 'Phase 9B preparation failed; stop.' }
python -m compileall -q app
if ($LASTEXITCODE -ne 0) { throw 'Python compilation failed; stop before migration.' }
python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Tests failed. Database NOT migrated. Send output for review.' }
Write-Host 'Tests passed. Applying migration...'
flask db upgrade
if ($LASTEXITCODE -ne 0) { throw 'Migration failed. Do not continue; send the error output.' }
flask db current
Write-Host 'Phase 9B migrated. Verify room-service orders and charges in browser.'
