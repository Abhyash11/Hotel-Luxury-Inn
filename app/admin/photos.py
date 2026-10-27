from pathlib import Path

from flask import (
    abort, current_app, flash, redirect, render_template,
    request, send_from_directory, url_for
)
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from . import bp
from ..auth.decorators import roles_required, permission_required
from ..extensions import db
from ..models.hotel import RoomType
from ..models.photo import HotelPhoto
from ..models.user import ROLE_ADMIN, ROLE_MANAGER, ROLE_RECEPTION
from ..services.photos import PhotoError, photo_directory, save_photo


PHOTO_MANAGERS = (ROLE_ADMIN, ROLE_MANAGER, ROLE_RECEPTION)


@bp.route("/hotel/photos", methods=["GET"])
@permission_required("hotel_photos")
def hotel_photos():
    photos = db.session.scalars(
        select(HotelPhoto).order_by(
            HotelPhoto.is_homepage.desc(),
            HotelPhoto.sort_order,
            HotelPhoto.id.desc(),
        )
    ).all()
    room_types = db.session.scalars(
        select(RoomType).order_by(RoomType.name)
    ).all()
    return render_template(
        "admin/hotel/photos.html",
        photos=photos,
        room_types=room_types,
    )


@bp.route("/hotel/photos/upload", methods=["POST"])
@permission_required("hotel_photos")
def hotel_photo_upload():
    raw_type = request.form.get("room_type_id", "").strip()
    room_type_id = None

    if raw_type:
        try:
            room_type_id = int(raw_type)
        except ValueError:
            abort(400)

        if db.session.get(RoomType, room_type_id) is None:
            abort(400)

    caption = request.form.get("caption", "").strip()
    if len(caption) > 160:
        flash("Caption must be 160 characters or fewer.", "danger")
        return redirect(url_for("admin.hotel_photos"))

    upload = request.files.get("photo")
    filename = None

    try:
        filename = save_photo(upload)
        photo = HotelPhoto(
            filename=filename,
            caption=caption or None,
            room_type_id=room_type_id,
            is_homepage=False,
            sort_order=0,
        )
        db.session.add(photo)
        db.session.commit()
        flash("Photograph uploaded successfully.", "success")
    except PhotoError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    except Exception:
        db.session.rollback()
        if filename:
            (photo_directory() / filename).unlink(missing_ok=True)
        current_app.logger.exception("Hotel photo upload failed")
        flash("Unable to save the photograph. Please try again.", "danger")

    return redirect(url_for("admin.hotel_photos"))



@bp.route("/hotel/photos/<int:photo_id>/edit", methods=["POST"])
@permission_required("hotel_photos")
def hotel_photo_edit(photo_id):
    photo = db.get_or_404(HotelPhoto, photo_id)
    raw_type = request.form.get("room_type_id", "").strip()
    caption = request.form.get("caption", "").strip()

    if len(caption) > 160:
        flash("Caption must be 160 characters or fewer.", "danger")
        return redirect(url_for("admin.hotel_photos"))

    room_type_id = None
    if raw_type:
        try:
            room_type_id = int(raw_type)
        except ValueError:
            abort(400)

        if db.session.get(RoomType, room_type_id) is None:
            abort(400)

    try:
        photo.room_type_id = room_type_id
        photo.caption = caption or None
        db.session.commit()
        flash("Photo details updated successfully.", "success")
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Photo update failed")
        flash("Could not update the photo.", "danger")

    return redirect(url_for("admin.hotel_photos"))


@bp.route("/hotel/photos/<int:photo_id>/homepage", methods=["POST"])
@permission_required("hotel_photos")
def hotel_photo_homepage(photo_id):
    photo = db.get_or_404(HotelPhoto, photo_id)

    try:
        for item in db.session.scalars(
            select(HotelPhoto).where(HotelPhoto.is_homepage.is_(True))
        ):
            item.is_homepage = False

        photo.is_homepage = True
        db.session.commit()
        flash("Homepage background updated.", "success")
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Homepage photo update failed")
        flash("Could not update the homepage photograph.", "danger")

    return redirect(url_for("admin.hotel_photos"))


@bp.route("/hotel/photos/<int:photo_id>/delete", methods=["POST"])
@permission_required("hotel_photos")
def hotel_photo_delete(photo_id):
    photo = db.get_or_404(HotelPhoto, photo_id)
    filename = photo.filename

    try:
        db.session.delete(photo)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Photo deletion failed")
        flash("Could not delete the photograph.", "danger")
        return redirect(url_for("admin.hotel_photos"))

    try:
        (photo_directory() / filename).unlink(missing_ok=True)
    except OSError:
        current_app.logger.exception("Photo file cleanup failed: %s", filename)

    flash("Photograph removed.", "success")
    return redirect(url_for("admin.hotel_photos"))


@bp.route("/hotel/photos/image/<int:photo_id>", methods=["GET"])
def hotel_photo_image(photo_id):
    photo = db.get_or_404(HotelPhoto, photo_id)

    # Only server-generated JPEG filenames are accepted.
    filename = photo.filename
    if (
        len(filename) != 36
        or not filename.endswith(".jpg")
        or not all(c in "0123456789abcdef" for c in filename[:-4])
    ):
        abort(404)

    return send_from_directory(
        photo_directory(),
        filename,
        mimetype="image/jpeg",
        max_age=3600,
    )
