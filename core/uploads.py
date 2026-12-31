"""Private photo uploads: unguessable names + EXIF stripping.

Student/teacher photos are personal data. Files get random names and
are served only through the authorised private-media view
(core.views.private_media), never as public /media/ links. EXIF data
(which can contain GPS location) is stripped on upload.
"""
import io
import uuid
from pathlib import Path


def private_photo_path(instance, filename):
    folder = "students" if instance.__class__.__name__ == "Student" else "teachers"
    suffix = Path(filename or "").suffix.lower() or ".jpg"
    return f"{folder}/{uuid.uuid4().hex}{suffix}"


def strip_exif(uploaded_file):
    """Return a cleaned copy of an uploaded image without EXIF data.

    Falls back to the original file if Pillow cannot process it
    (the image validator has already rejected non-images).
    """
    try:
        from PIL import Image
        from django.core.files.base import ContentFile

        uploaded_file.seek(0)
        image = Image.open(uploaded_file)
        image.load()
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=88)
        name = Path(uploaded_file.name or "photo.jpg").stem + ".jpg"
        return ContentFile(buffer.getvalue(), name=name)
    except Exception:
        try:
            uploaded_file.seek(0)
        except Exception:
            pass
        return uploaded_file
