"""PNG screenshots → WebP for docs/images/ (`make screenshots`). Run from backend/ (Pillow).

uv run python ../e2e/stack/compress.py <in.png> <out.webp> [max width]
"""

import sys

from PIL import Image

source, target = sys.argv[1], sys.argv[2]
max_width = int(sys.argv[3]) if len(sys.argv) > 3 else 1600
with Image.open(source) as img:
    img = img.convert("RGB")
    if img.width > max_width:
        img = img.resize((max_width, round(img.height * max_width / img.width)), Image.LANCZOS)
    img.save(target, "WEBP", quality=80, method=6)
