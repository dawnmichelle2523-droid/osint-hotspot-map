"""Optional Vercel Blob persistence for the portal SQLite snapshot.

Local development and tests keep the database on disk. On Vercel, set
BLOB_READ_WRITE_TOKEN (created when a Blob store is connected to the
project) so the snapshot survives serverless cold starts. The REST calls
use the requests package already required by the map.
"""

from __future__ import annotations

import os
from pathlib import Path

import requests

BLOB_API = "https://blob.vercel-storage.com"
BLOB_KEY = "portal/portal.db"
TIMEOUT = 30


def blob_token() -> str:
    return (
        (os.environ.get("BLOB_READ_WRITE_TOKEN") or "").strip()
        or (os.environ.get("VERCEL_BLOB_READ_WRITE_TOKEN") or "").strip()
    )


def blob_enabled() -> bool:
    mode = (os.environ.get("PORTAL_STORAGE") or "auto").strip().lower()
    if mode in {"local", "sqlite", "disk"}:
        return False
    if mode in {"blob", "vercel-blob", "vercel_blob"}:
        return bool(blob_token())
    return bool(blob_token())


def _headers(content_type: str | None = None) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {blob_token()}",
        "x-api-version": "11",
        "x-add-random-suffix": "0",
        "x-allow-overwrite": "1",
        "x-access": (os.environ.get("PORTAL_BLOB_ACCESS") or "private").strip() or "private",
    }
    if content_type:
        headers["x-content-type"] = content_type
        headers["Content-Type"] = content_type
    return headers


def download_snapshot(target: Path) -> bool:
    """Fetch the remote snapshot into target. Return True when bytes were written."""
    if not blob_enabled():
        return False
    try:
        response = requests.get(
            f"{BLOB_API}/{BLOB_KEY}",
            headers=_headers(),
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        print(f"Portal blob download failed: {exc.__class__.__name__}.")
        return False
    if response.status_code == 404:
        return False
    if response.status_code >= 400:
        print(f"Portal blob download failed: HTTP {response.status_code}.")
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".db.download")
    tmp.write_bytes(response.content)
    tmp.replace(target)
    return True


def upload_snapshot(source: Path) -> bool:
    if not blob_enabled() or not source.is_file():
        return False
    try:
        response = requests.put(
            f"{BLOB_API}/{BLOB_KEY}",
            headers=_headers("application/vnd.sqlite3"),
            data=source.read_bytes(),
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        print(f"Portal blob upload failed: {exc.__class__.__name__}.")
        return False
    if response.status_code >= 400:
        print(f"Portal blob upload failed: HTTP {response.status_code}.")
        return False
    return True
