import os

from django.core.exceptions import ValidationError

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2 MB


def validate_submitted_image_size(file):
    """Enforce the 2 MB limit on the file as submitted.

    Forms must call this BEFORE any re-encoding (e.g. EXIF stripping),
    otherwise a large upload that shrinks during processing would
    bypass the documented limit (deep audit finding U07).
    """
    size = getattr(file, "size", 0) or 0
    if size > MAX_IMAGE_SIZE:
        raise ValidationError("Image must be 2 MB or smaller.")


def validate_image_upload(file):
    """Reject non-image or oversized uploads (photos only)."""
    ext = os.path.splitext(getattr(file, "name", ""))[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError("Upload a JPG, PNG or WebP image.")
    size = getattr(file, "size", 0) or 0
    if size > MAX_IMAGE_SIZE:
        raise ValidationError("Image must be 2 MB or smaller.")
    content_type = getattr(file, "content_type", "")
    if content_type and not content_type.startswith("image/"):
        raise ValidationError("The uploaded file is not an image.")
    # Open the file with Pillow so a renamed non-image, a format that
    # does not match its extension, or a huge decompression-bomb
    # image is rejected before it is stored.
    try:
        from PIL import Image

        file.seek(0)
        with Image.open(file) as image:
            image.verify()
            width, height = image.size
            image_format = (image.format or "").lower()
        file.seek(0)
    except Exception:
        raise ValidationError("The uploaded file is not a valid image.")
    expected = {".jpg": "jpeg", ".jpeg": "jpeg",
                ".png": "png", ".webp": "webp"}[ext]
    if image_format != expected:
        raise ValidationError("Image format does not match its file extension.")
    if width > 4000 or height > 4000:
        raise ValidationError("Image dimensions must be 4000 x 4000 or smaller.")
