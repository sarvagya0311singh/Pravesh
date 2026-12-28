"""Covers stored in the database, served at /media/... (STORAGE_BACKEND=database, D-085).

Free Neon and Render bandwidth is small (5 GB a month each), so caches must do most of the
work. A key is never reused for different bytes, which makes every answer cacheable for a
year:
- `Cache-Control: public, max-age=31536000, immutable` for browsers;
- `CDN-Cache-Control` with the same value, which Vercel's CDN honours on rewrites to an
  external origin, so one copy per region is fetched from the API;
- an ETag (from the key), so a revalidation is a 304 with no body.

Only keys of the shape the app itself creates are looked up; anything else (path tricks,
other folders, other extensions) is a 404 without touching the database.
"""

import hashlib
import re
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status

from app.core.storage import MEDIA_URL_PREFIX, DatabaseStorage

router = APIRouter()

KEY_PATTERN = re.compile(
    r"covers/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[0-9a-z]{1,64}\.webp"
)
CONTENT_TYPES = frozenset({"image/webp"})
ONE_YEAR = "public, max-age=31536000, immutable"


def etag_for(key: str) -> str:
    return '"' + hashlib.sha256(key.encode()).hexdigest()[:32] + '"'


def _not_found() -> Response:
    return Response(status_code=status.HTTP_404_NOT_FOUND, headers={"Cache-Control": "no-store"})


@router.api_route(MEDIA_URL_PREFIX + "/{key:path}", methods=["GET", "HEAD"])
async def media(
    key: str,
    storage: Annotated[DatabaseStorage, Depends(DatabaseStorage)],
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    if not KEY_PATTERN.fullmatch(key):
        return _not_found()
    etag = etag_for(key)
    headers = {
        "Cache-Control": ONE_YEAR,
        "CDN-Cache-Control": ONE_YEAR,
        "ETag": etag,
        "X-Content-Type-Options": "nosniff",
    }
    # The bytes behind a key never change, so a matching ETag is answered without reading
    # the database at all.
    if if_none_match is not None and etag in (t.strip() for t in if_none_match.split(",")):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    found = await storage.load(key)
    if found is None:
        return _not_found()
    content_type, data = found
    if content_type not in CONTENT_TYPES:
        return _not_found()
    return Response(content=data, media_type=content_type, headers=headers)
