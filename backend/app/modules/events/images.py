"""Cover image processing (D-028b).

The file type is decided by Pillow reading the actual bytes, never by the name or the
browser's content type. Output is always a fresh WebP (max 1600px wide) written from pixel
data only, so EXIF (including GPS), XMP and other metadata never survive.
"""

import io
import warnings

from PIL import Image, ImageOps

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_WIDTH = 1600
ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
# Refuse "decompression bombs": tiny files that expand to huge images in memory.
MAX_PIXELS = 50_000_000
WEBP_QUALITY = 82


class InvalidImageError(Exception):
    pass


def process_cover(data: bytes) -> bytes:
    """Validate an uploaded image and return it as a clean WebP. Raises InvalidImageError."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as probe:
                if probe.format not in ALLOWED_FORMATS:
                    raise InvalidImageError
                if probe.width * probe.height > MAX_PIXELS:
                    raise InvalidImageError
                probe.verify()  # structural check; the image can't be used after this
            with Image.open(io.BytesIO(data)) as opened:
                opened.load()
                # Apply the camera's rotation before the EXIF that describes it is dropped.
                img: Image.Image = ImageOps.exif_transpose(opened)
                has_alpha = img.mode in ("RGBA", "LA") or (
                    img.mode == "P" and "transparency" in img.info
                )
                img = img.convert("RGBA" if has_alpha else "RGB")
                if img.width > MAX_WIDTH:
                    height = round(img.height * MAX_WIDTH / img.width)
                    img = img.resize((MAX_WIDTH, max(1, height)), Image.Resampling.LANCZOS)
                out = io.BytesIO()
                # No exif=, icc_profile= or xmp= arguments: only pixels are written.
                img.save(out, format="WEBP", quality=WEBP_QUALITY, method=4)
                return out.getvalue()
    except InvalidImageError:
        raise
    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise InvalidImageError from exc
