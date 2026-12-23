"""Small real image fixtures, including a private EXIF tag."""
from io import BytesIO

from PIL import Image
from apps.core.photos import register_heif_opener  # register HEIF


def picture(fmt, metadata=False):
    output = BytesIO()
    image = Image.new("RGB", (32, 24), "white")
    kwargs = {"quality": 88}
    if metadata:
        tags = Image.Exif()
        tags[270] = "private location"
        tags[274] = 6
        kwargs["exif"] = tags.tobytes()
    image.save(output, fmt, **kwargs)
    return output.getvalue()


PNG = picture("PNG")
JPG = picture("JPEG")
