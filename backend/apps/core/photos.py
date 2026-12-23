"""Normalise untrusted image uploads before writing anything to storage."""
from io import BytesIO

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from apps.core.api import ApiError

register_heif_opener()
FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "HEIF": "heic"}
MAX_PIXELS = 25_000_000


def clean_photo(data, expected=None, *, limit=15 * 1024 * 1024):
    if len(data) > limit:
        raise ApiError(413, "Photo is too large")
    try:
        with Image.open(BytesIO(data), formats=list(FORMATS)) as image:
            ext = FORMATS[image.format]
            if expected and ext != ("jpg" if expected == "jpeg" else expected):
                raise ApiError(415, "Photo format does not match the upload")
            if max(image.size) > 10000 or image.width * image.height > MAX_PIXELS:
                raise ApiError(413, "Choose a smaller photo (up to 25 megapixels)")
            if getattr(image, "is_animated", False):
                raise ApiError(415, "Please choose a still photo")
            if ext == "jpg":
                image.draft("RGB", (2048, 2048))
            image.thumbnail((2560, 2560), Image.Resampling.LANCZOS)
            ImageOps.exif_transpose(image, in_place=True)
            mode = "RGBA" if ext in ("webp", "png") and ("A" in image.getbands() or "transparency" in image.info) else "RGB"
            pixels = image.convert(mode)
            pixels.info.clear()
            output = BytesIO()
            fmt = "JPEG" if ext == "heic" else image.format
            pixels.save(output, format=fmt, quality=88)
            if output.tell() > limit:
                raise ApiError(413, "Processed photo is too large")
            return output.getvalue(), FORMATS[fmt]
    except Image.DecompressionBombError:
        raise ApiError(413, "Choose a smaller photo") from None
    except (OSError, ValueError, SyntaxError, EOFError, OverflowError, RuntimeError, TypeError):
        raise ApiError(415, "Please upload a JPG, PNG, WEBP or HEIC photo") from None
