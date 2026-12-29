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
# Refuse "decompression bombs": tiny files that expand to huge images in memory. The limits
# keep the worst case inside the free Render plan's 512 MB (Milestone 14, D-085; it was 50
# million for every format). A JPEG is decoded at reduced size (draft below), so a
# 6000 x 4000 camera photo is fine; PNG and WebP are always decoded in full, and with
# transparency take several full-size copies, so they stop at 12 million (4000 x 3000).
MAX_PIXELS = {"JPEG": 25_000_000, "PNG": 12_000_000, "WEBP": 12_000_000}
WEBP_QUALITY = 82


class InvalidImageError(Exception):
    pass


class TooManyPixelsError(InvalidImageError):
    """A real image, but more than MAX_PIXELS for its format."""

    def __init__(self, limit: int) -> None:
        super().__init__(limit)
        self.limit = limit


def process_cover(data: bytes) -> bytes:
    """Validate an uploaded image and return it as a clean WebP. Raises InvalidImageError."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as probe:
                if probe.format not in ALLOWED_FORMATS:
                    raise InvalidImageError
                limit = MAX_PIXELS[probe.format]
                if probe.width * probe.height > limit:
                    raise TooManyPixelsError(limit)
                probe.verify()  # structural check; the image can't be used after this
            with Image.open(io.BytesIO(data)) as opened:
                # Memory matters (512 MB on the free Render plan, Milestone 14, D-085): at most
                # one full-size copy of the pixels may exist at a time.
                if opened.format == "JPEG":
                    # Decode a large JPEG at 1/2, 1/4 or 1/8 size, never smaller than the
                    # output needs: a 24 MP photo then takes a quarter of the memory.
                    opened.draft("RGB", (MAX_WIDTH, 1))
                opened.load()
                img: Image.Image = opened
                # Apply the camera's rotation before the EXIF that describes it is dropped.
                ImageOps.exif_transpose(img, in_place=True)
                has_alpha = img.mode in ("RGBA", "LA") or (
                    img.mode == "P" and "transparency" in img.info
                )
                if img.mode not in ("RGB", "RGBA", "L", "LA"):
                    img = img.convert("RGBA" if has_alpha else "RGB")
                # Shrink before anything else, so later steps work on the small image.
                if img.width > MAX_WIDTH:
                    height = round(img.height * MAX_WIDTH / img.width)
                    img = img.resize(
                        (MAX_WIDTH, max(1, height)), Image.Resampling.LANCZOS, reducing_gap=3.0
                    )
                    opened.close()  # frees the full-size pixels now
                img = img.convert("RGBA" if has_alpha else "RGB")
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
