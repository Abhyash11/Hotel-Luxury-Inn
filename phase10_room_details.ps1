$ErrorActionPreference = 'Stop'
if (-not (Test-Path 'app/public/routes.py') -or -not (Test-Path 'app/templates/public/rooms.html')) { throw 'Run from hotel_restaurant project root.' }
@'
from pathlib import Path
from datetime import datetime
import shutil, re
root=Path.cwd()
routes=root/'app/public/routes.py'
rooms=root/'app/templates/public/rooms.html'
detail=root/'app/templates/public/room_detail.html'
backup=root/'backups'/('room_details_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
source=routes.read_text(encoding='utf-8-sig')
html=rooms.read_text(encoding='utf-8-sig')
if 'def search_rooms():' not in source or 'def book_room(type_id):' not in source or 'class="hli-room-card"' not in html:
    raise SystemExit('Unexpected project version; no files changed.')
if 'def room_detail(type_id):' in source:
    raise SystemExit('Room detail route already exists; no files changed.')
if detail.exists():
    raise SystemExit('Room detail template already exists; no files changed.')
if not re.search(r'from\s+\.\.models\.hotel\s+import\s+.*RoomType',source):
    raise SystemExit('Cannot verify RoomType import; no files changed.')
if 'from flask import' not in source or 'render_template' not in source or 'abort' not in source:
    raise SystemExit('Cannot verify Flask imports; no files changed.')
if 'from ..extensions import db' not in source:
    raise SystemExit('Cannot verify db import; no files changed.')
backup.mkdir(parents=True)
shutil.copy2(routes,backup/'routes.py')
shutil.copy2(rooms,backup/'rooms.html')
newroute='''@bp.get("/rooms/<int:type_id>")
def room_detail(type_id):
    room_type = db.session.get(RoomType, type_id)
    if room_type is None or not room_type.active:
        abort(404)
    photos = HotelPhoto.query.filter_by(room_type_id=type_id).order_by(
        HotelPhoto.sort_order, HotelPhoto.id
    ).all()
    return render_template(
        "public/room_detail.html",
        room_type=room_type,
        photos=photos,
        today=date.today().isoformat(),
    )


'''
# Insert before booking POST route; leave existing reservation behavior unchanged.
anchor='@bp.route("/rooms/<int:type_id>/book", methods=["POST"])'
if anchor not in source: raise SystemExit('Booking route anchor not found; no files changed.')
source=source.replace(anchor,newroute+anchor,1)
# Add public room catalog, independent of date search.
anchor='    return render_template(\n        "public/rooms.html",'
if anchor not in source: raise SystemExit('Rooms template call not found; no files changed.')
source=source.replace(anchor,'    catalog = RoomType.query.filter_by(active=True).order_by(RoomType.id).all()\n'+anchor,1)
source=source.replace('        "public/rooms.html",\n','        "public/rooms.html",\n        catalog=catalog,\n',1)
# Add a visible View Room link to existing availability cards.
needle='        <h3>{{ item.room_type.name }}</h3>'
if needle not in html: raise SystemExit('Card heading not found; no files changed.')
html=html.replace(needle,needle+'\n        <p><a class="btn btn-outline-dark" href="{{ url_for(\'public.room_detail\', type_id=item.room_type.id) }}">VIEW ROOM DETAILS &amp; PHOTOS</a></p>',1)
# Replace initial empty state with browsable catalog. Search results and booking forms remain intact.
needle='''  <div class="hli-empty">
    <h2>Find your perfect stay</h2>
    <p>Select your dates above to see available rooms and prices.</p>
  </div>'''
if needle not in html: raise SystemExit('Initial empty state not found; no files changed.')
replacement='''  <div class="hli-results-heading">
    <h2>Explore Our Rooms</h2>
    <p>View photos and details first, then check availability for your dates.</p>
  </div>
  {% for room_type in catalog %}
  <article class="hli-room-card">
    <div class="hli-room-gallery">
      {% set photos = (room_photos | default({})).get(room_type.id, []) %}
      {% if photos %}
      <img src="{{ url_for('admin.hotel_photo_image', photo_id=photos[0].id) }}" alt="{{ photos[0].caption or room_type.name }}" loading="lazy">
      {% else %}
      <div class="hli-room-placeholder"><span>{{ room_type.name }}</span><small>Room photos coming soon</small></div>
      {% endif %}
    </div>
    <div class="hli-room-info">
      <div class="hli-section-kicker">HOTEL LUXURY INN</div>
      <h3>{{ room_type.name }}</h3>
      <p>{{ room_type.description or 'Comfortable hotel accommodation' }}</p>
      <p>From NPR {{ '%.2f'|format(room_type.base_rate_cents / 100) }} per night (base rate; actual total depends on dates).</p>
      <a class="hli-dark-button hli-submit" href="{{ url_for('public.room_detail', type_id=room_type.id) }}">VIEW ROOM</a>
    </div>
  </article>
  {% else %}
  <div class="hli-empty"><h2>Rooms coming soon</h2><p>Please contact the hotel for availability.</p></div>
  {% endfor %}'''
html=html.replace(needle,replacement,1)
detail_html='''{% extends "base.html" %}
{% block title %}{{ room_type.name }} - {{ business_name }}{% endblock %}
{% block content %}
<section class="container py-4">
  <p><a href="{{ url_for('public.search_rooms') }}">&larr; All rooms</a></p>
  <div class="hli-section-kicker">HOTEL LUXURY INN</div>
  <h1>{{ room_type.name }}</h1>
  <p>{{ room_type.description or 'Comfortable hotel accommodation' }}</p>
  <h2>Room Photos</h2>
  {% if photos %}
  <div class="row g-3 mb-4">
    {% for photo in photos %}
    <div class="col-md-6 col-lg-4">
      <a href="{{ url_for('admin.hotel_photo_image', photo_id=photo.id) }}" target="_blank" rel="noopener">
        <img class="img-fluid rounded" src="{{ url_for('admin.hotel_photo_image', photo_id=photo.id) }}" alt="{{ photo.caption or room_type.name }}" loading="lazy">
      </a>
      {% if photo.caption %}<p>{{ photo.caption }}</p>{% endif %}
    </div>
    {% endfor %}
  </div>
  {% else %}<p>Photos coming soon.</p>{% endif %}
  <h2>Room Rate</h2>
  <p>Base rate: NPR {{ '%.2f'|format(room_type.base_rate_cents / 100) }} per night. The final price depends on your stay dates.</p>
  <h2>Check Availability</h2>
  <form method="get" action="{{ url_for('public.search_rooms') }}" class="row g-3 mb-4">
    <div class="col-md-3"><label class="form-label" for="ci">Check-in</label><input class="form-control" id="ci" name="check_in" type="date" min="{{ today }}" required></div>
    <div class="col-md-3"><label class="form-label" for="co">Check-out</label><input class="form-control" id="co" name="check_out" type="date" min="{{ today }}" required></div>
    <div class="col-md-2"><label class="form-label" for="ad">Adults</label><input class="form-control" id="ad" name="adults" type="number" min="1" value="2" required></div>
    <div class="col-md-2"><label class="form-label" for="ch">Children</label><input class="form-control" id="ch" name="children" type="number" min="0" value="0" required></div>
    <div class="col-md-2 d-flex align-items-end"><button class="btn btn-dark" type="submit">CHECK</button></div>
  </form>
  <p class="text-muted">After checking availability, choose this room type in the results to request a reservation. Individual room numbers are assigned by the hotel.</p>
</section>
{% endblock %}
'''
# Validate Python syntax before replacing files.
compile(source,str(routes),'exec')
try:
    routes.write_text(source,encoding='utf-8')
    rooms.write_text(html,encoding='utf-8')
    detail.write_text(detail_html,encoding='utf-8')
except Exception:
    shutil.copy2(backup/'routes.py',routes)
    shutil.copy2(backup/'rooms.html',rooms)
    if detail.exists(): detail.unlink()
    raise
print('Room catalog and details installed. Backup:',backup)
print('No database records or migrations changed.')
'@ | python -
if ($LASTEXITCODE -ne 0) { throw 'Installation stopped. Review the error above.' }
python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Tests failed. Restore routes.py and rooms.html from the printed backup and remove app/templates/public/room_detail.html.' }
Write-Host 'Tests passed. Open http://127.0.0.1:5000/rooms'
