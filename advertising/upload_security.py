"""Content-based validation for advertising image and video uploads.

Filename and browser-supplied MIME type are not trusted. These checks reject
oversized and obviously mismatched files before model storage. They are not a
replacement for malware scanning or full video decoding.
"""
import warnings

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


IMAGE_MAX_BYTES = 5 * 1024 * 1024
VIDEO_MAX_BYTES = 100 * 1024 * 1024
IMAGE_MAX_PIXELS = 40_000_000
IMAGE_FORMATS = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
}


def _extension(uploaded_file):
    name = getattr(uploaded_file, "name", "") or ""
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def _rewind(uploaded_file):
    try:
        uploaded_file.seek(0)
    except (AttributeError, OSError):
        pass


def validate_image_upload(uploaded_file, *, max_bytes=IMAGE_MAX_BYTES):
    """Validate a JPEG/PNG/WebP by decoding its image structure with Pillow."""
    if not uploaded_file:
        return uploaded_file
    if getattr(uploaded_file, "size", 0) < 1:
        raise ValidationError("The image is empty.")
    if uploaded_file.size > max_bytes:
        raise ValidationError("Image cannot exceed 5 MB.")
    extension = "." + _extension(uploaded_file)
    expected_format = IMAGE_FORMATS.get(extension)
    if not expected_format:
        raise ValidationError("Use a JPG, PNG or WebP image.")

    try:
        _rewind(uploaded_file)
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(uploaded_file) as image:
                if image.format != expected_format:
                    raise ValidationError("The image content does not match its file extension.")
                width, height = image.size
                if width < 1 or height < 1 or width * height > IMAGE_MAX_PIXELS:
                    raise ValidationError("Image dimensions are invalid or too large.")
                image.verify()
    except ValidationError:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        ValueError,
    ) as exc:
        raise ValidationError("The uploaded file is not a valid supported image.") from exc
    finally:
        _rewind(uploaded_file)
    return uploaded_file


def validate_video_upload(uploaded_file, *, max_bytes=VIDEO_MAX_BYTES):
    """Check MP4/WebM container signatures and enforce the 100 MB size limit."""
    if not uploaded_file:
        return uploaded_file
    if getattr(uploaded_file, "size", 0) < 12:
        raise ValidationError("The video file is empty or invalid.")
    if uploaded_file.size > max_bytes:
        raise ValidationError("Video file cannot exceed 100 MB.")
    extension = _extension(uploaded_file)
    if extension not in {"mp4", "webm"}:
        raise ValidationError("Upload an MP4 or WebM video file.")

    try:
        _rewind(uploaded_file)
        header = uploaded_file.read(16)
        is_mp4 = len(header) >= 12 and header[4:8] == b"ftyp"
        is_webm = header.startswith(b"\x1a\x45\xdf\xa3")
        if (extension == "mp4" and not is_mp4) or (extension == "webm" and not is_webm):
            raise ValidationError("The video content does not match its file extension.")
    finally:
        _rewind(uploaded_file)
    return uploaded_file

def reject_direct_media_upload(uploaded_file):
    """Fail closed when a legacy form/API tries to store media outside quarantine.

    Existing committed files may still be referenced during record edits. New
    uploads must use the authenticated private-quarantine workflow, which
    requires malware scanning and moderation before any public delivery.
    """
    if uploaded_file and hasattr(uploaded_file, "read") and not getattr(uploaded_file, "_committed", False):
        raise ValidationError(
            "Direct media uploads are disabled. Upload through the private media quarantine so malware scanning and moderation can run."
        )
    return uploaded_file

