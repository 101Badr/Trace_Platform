"""Upload validation — never trust the file name or the browser's content type."""

from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}


def validate_image_file(uploaded_file) -> None:
    """Size limit + extension + real image content verified with Pillow."""
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if uploaded_file.size > max_bytes:
        raise ValidationError(f"حجم الصورة «{uploaded_file.name}» يتجاوز {settings.MAX_UPLOAD_SIZE_MB} ميجابايت.")
    extension = uploaded_file.name.rsplit(".", 1)[-1].lower() if "." in uploaded_file.name else ""
    if extension not in ALLOWED_EXTENSIONS:
        raise ValidationError(f"الملف «{uploaded_file.name}» ليس صورة مدعومة (JPG، PNG، WEBP).")
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValidationError(f"الملف «{uploaded_file.name}» تالف أو ليس صورة حقيقية.") from exc
    finally:
        uploaded_file.seek(0)
    if image_format not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError(f"صيغة «{uploaded_file.name}» غير مدعومة.")
