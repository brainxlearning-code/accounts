"""Bunny.net storage upload for receipt files.

Uploads bytes to a Bunny Storage Zone via HTTP PUT and returns a public CDN URL.
Falls back to local disk (served at /uploads) when Bunny isn't configured, so the
feature works out of the box in development.
"""

from __future__ import annotations

import os
import urllib.request
from pathlib import Path

from app.core.config import settings


def _bunny_configured() -> bool:
    return bool(settings.BUNNY_API_KEY and settings.BUNNY_STORAGE_ZONE)


def _storage_host() -> str:
    # The main region (DE / Falkenstein) uses the bare host; others are prefixed.
    region = settings.BUNNY_REGION.strip().lower()
    if region in ("", "de"):
        return "storage.bunnycdn.com"
    return f"{region}.storage.bunnycdn.com"


def upload_bytes(content: bytes, path: str, content_type: str = "application/octet-stream") -> str:
    """Store `content` at `path` (relative key) and return its public URL.

    `path` should NOT include the storage zone — e.g. "brainxlearning/brainx_accounts/abc.jpg".
    """
    if _bunny_configured():
        url = f"https://{_storage_host()}/{settings.BUNNY_STORAGE_ZONE}/{path}"
        req = urllib.request.Request(
            url,
            data=content,
            method="PUT",
            headers={
                "AccessKey": settings.BUNNY_API_KEY,
                "Content-Type": content_type,
                "accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resp.status not in (200, 201):
                raise RuntimeError(f"Bunny upload failed: HTTP {resp.status}")
        base = settings.BUNNY_CDN_URL.rstrip("/")
        if base:
            return f"{base}/{path}"
        # No pull zone configured — return the storage URL (not publicly cached).
        return url

    # ---- Local fallback ----
    dest = Path(settings.UPLOAD_DIR) / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)
    return f"/uploads/{path}"


def local_dir() -> str:
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    return settings.UPLOAD_DIR
