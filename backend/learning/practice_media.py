"""Private bounded raster drawings; arbitrary upload bytes never reach rendering."""

import base64
import io
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from backend.errors import DomainError

MAX_BYTES = 2 * 1024 * 1024
MAX_PIXELS = 2_000_000


def normalize_drawing(value):
    if not value:
        return None
    try:
        raw = base64.b64decode(value, validate=True)
        if len(raw) > MAX_BYTES:
            raise ValueError("Drawing is too large")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as probe:
                if (
                    probe.format not in {"PNG", "JPEG"}
                    or probe.width * probe.height > MAX_PIXELS
                    or probe.width > 2000
                    or probe.height > 2000
                ):
                    raise ValueError("Unsupported drawing dimensions or format")
                probe.verify()
            with Image.open(io.BytesIO(raw)) as source:
                source = ImageOps.exif_transpose(source)
                image = Image.new("RGB", source.size, "white")
                rgba = source.convert("RGBA")
                image.paste(rgba, mask=rgba.getchannel("A"))
                output = io.BytesIO()
                image.save(output, format="PNG")
        if len(output.getvalue()) > MAX_BYTES:
            raise ValueError("Normalized drawing is too large")
        return base64.b64encode(output.getvalue()).decode("ascii")
    except (
        ValueError,
        OSError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:
        raise DomainError(
            "Use a PNG/JPEG drawing up to 2 MB, 2000 pixels per side and two million pixels total."
        ) from error
