"""Uploaded and generated files: a local folder, or a private Cloud Storage bucket when GCS_BUCKET is set.

Files are always addressed as /media/<path>. The API serves that path to signed-in users only.
"""

from __future__ import annotations

import asyncio
import mimetypes
import os
from pathlib import Path

MEDIA_DIR = Path(os.getenv("LOCAL_MEDIA_DIR", "./media")).resolve()
GCS_BUCKET = os.getenv("GCS_BUCKET", "")


def _blob(path: str):
    from google.cloud import storage

    return storage.Client().bucket(GCS_BUCKET).blob(path)


def local_path(path: str) -> Path | None:
    """The file for a /media path, or None when it is missing or points outside the media folder."""
    file = (MEDIA_DIR / path).resolve()
    return file if file.is_relative_to(MEDIA_DIR) and file.is_file() else None


async def save(data: bytes, path: str) -> str:
    if GCS_BUCKET:
        kind = mimetypes.guess_type(path)[0] or "application/octet-stream"
        await asyncio.to_thread(_blob(path).upload_from_string, data, content_type=kind)
    else:
        file = MEDIA_DIR / path
        file.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(file.write_bytes, data)
    return f"/media/{path}"


async def save_file(source: Path, path: str) -> str:
    if GCS_BUCKET:
        kind = mimetypes.guess_type(path)[0] or "application/octet-stream"
        await asyncio.to_thread(_blob(path).upload_from_filename, str(source), content_type=kind)
    else:
        file = MEDIA_DIR / path
        file.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(source.replace, file)
    return f"/media/{path}"


async def read_remote(path: str) -> bytes | None:
    """shortcut: loads the whole object into memory, switch to signed URLs if clips get large."""
    blob = _blob(path)
    return await asyncio.to_thread(blob.download_as_bytes) if await asyncio.to_thread(blob.exists) else None


def public_uri(uri: str | None) -> str | None:
    """Rewrite addresses saved by older versions (localhost URLs, disk paths, gs://) to /media/<path>."""
    if not uri:
        return uri
    cleaned = uri.replace("\\", "/")
    if cleaned.startswith("gs://"):
        return "/media/" + cleaned[5:].split("/", 1)[-1]
    if "media/" in cleaned and ("localhost" in cleaned or "127.0.0.1" in cleaned or "://" not in cleaned):
        return "/media/" + cleaned.rsplit("media/", 1)[1]
    return uri
