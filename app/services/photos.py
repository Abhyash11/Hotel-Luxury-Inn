from io import BytesIO
from pathlib import Path
from uuid import uuid4

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError


class PhotoError(ValueError):
    pass


def photo_directory():
    directory = Path(current_app.instance_path) / "hotel_photos"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def save_photo(upload):
    if not upload or not upload.filename:
        raise PhotoError("Please select a photograph.")

    allowed = {"JPEG", "PNG", "WEBP"}

    try:
        data = upload.read(5 * 1024 * 1024 + 1)

        if len(data) > 5 * 1024 * 1024:
            raise PhotoError("The photograph must be smaller than 5 MB.")

        with Image.open(BytesIO(data)) as original:
            if original.format not in allowed:
                raise PhotoError("Only JPEG, PNG and WebP photos are allowed.")

            if original.width * original.height > 24_000_000:
                raise PhotoError("Image dimensions are too large.")

            original.verify()

        with Image.open(BytesIO(data)) as original:
            image = ImageOps.exif_transpose(original)
            image.thumbnail((2200, 2200))
            image = image.convert("RGB")

            filename = uuid4().hex + ".jpg"
            destination = photo_directory() / filename

            image.save(
                destination,
                format="JPEG",
                quality=85,
                optimize=True,
            )

        return filename

    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise PhotoError("The selected file is not a valid photograph.")
