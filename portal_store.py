"""Persistent store for portal accounts, reports, subscribers, PDFs, and records.

Local development and tests use SQLite plus files under the existing writable
data directory. On Vercel, set BLOB_READ_WRITE_TOKEN so the SQLite snapshot and
each PDF are copied to a private Vercel Blob store after every write and
restored on a cold start. DATABASE_URL is reserved for a later Postgres/Turso
backend; Stage 1 keeps SQLite as the query engine.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

import analytics_store
import portal_config

ROOT = Path(__file__).resolve().parent
_LOCK = threading.RLock()
_HYDRATED = False
_LAST_SNAPSHOT_HASH = ""
_SCHEMA_READY = False
_BLOB_API = "https://vercel.com/api/blob"
_BLOB_API_VERSION = "13"
_DEFAULT_SNAPSHOT_PATH = "portal/portal.db"
PDF_MAGIC = b"%PDF"


class PortalPersistError(RuntimeError):
    """Raised when a portal write cannot be copied to durable Blob storage."""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def blob_token() -> str:
    return (os.environ.get("BLOB_READ_WRITE_TOKEN") or "").strip()


def blob_enabled() -> bool:
    backend = (os.environ.get("PORTAL_STORAGE") or "").strip().lower()
    if backend in {"local", "sqlite", "file"}:
        return False
    if backend in {"blob", "vercel-blob", "vercel_blob"}:
        return bool(blob_token())
    return bool(blob_token())


def blob_access() -> str:
    access = (os.environ.get("PORTAL_BLOB_ACCESS") or "private").strip().lower() or "private"
    return access if access in {"private", "public"} else "private"


def blob_store_id() -> str:
    configured = (os.environ.get("BLOB_STORE_ID") or "").strip()
    if configured.startswith("store_"):
        configured = configured[len("store_") :]
    if configured:
        return configured
    parts = blob_token().split("_")
    if len(parts) >= 5 and parts[0] == "vercel" and parts[1] == "blob" and parts[2] == "rw":
        return parts[3]
    return ""


def blob_snapshot_path() -> str:
    raw = (os.environ.get("PORTAL_BLOB_SNAPSHOT_PATH") or _DEFAULT_SNAPSHOT_PATH).strip()
    cleaned = raw.lstrip("/")
    parts = [part for part in cleaned.split("/") if part and part not in {".", ".."}]
    if not parts:
        return _DEFAULT_SNAPSHOT_PATH
    return "/".join(parts)


def blob_prefix() -> str:
    snapshot = blob_snapshot_path()
    if "/" not in snapshot:
        return ""
    return snapshot.rsplit("/", 1)[0]


def blob_object_path(*parts: str) -> str:
    prefix = blob_prefix()
    suffix = "/".join(str(part).strip("/") for part in parts if str(part).strip("/"))
    if prefix and suffix:
        return f"{prefix}/{suffix}"
    return prefix or suffix


def data_dir() -> Path:
    override = (os.environ.get("PORTAL_DATA_DIR") or "").strip()
    if override:
        path = Path(override).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path
    folder = Path(analytics_store.resolve_data_dir()) / "portal"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def db_path() -> Path:
    return data_dir() / "portal.db"


def pdf_dir() -> Path:
    folder = data_dir() / "pdfs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def cover_dir() -> Path:
    folder = data_dir() / "covers"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path()), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _redact_blob_text(value: str) -> str:
    text = str(value or "")
    token = blob_token()
    if token:
        text = text.replace(token, "[redacted]")
    return text


def _blob_error_detail(response: requests.Response | None, exc: Exception | None = None) -> str:
    parts: list[str] = []
    if response is not None:
        parts.append(f"HTTP {response.status_code}")
        code = ""
        message = ""
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                code = str(error.get("code") or "").strip()
                message = str(error.get("message") or "").strip()
            elif error:
                message = str(error).strip()
        if not message:
            message = (response.text or response.reason or "").strip()
        if code:
            parts.append(code)
        if message:
            parts.append(_redact_blob_text(message)[:240])
    elif exc is not None:
        parts.append(exc.__class__.__name__)
        detail = _redact_blob_text(str(exc)).strip()
        if detail:
            parts.append(detail[:240])
    return ": ".join(part for part in parts if part) or "unknown Blob error"


def _log_blob_failure(action: str, response: requests.Response | None = None, exc: Exception | None = None) -> str:
    detail = _blob_error_detail(response, exc)
    print(f"{action}: {detail}.")
    return detail


def _blob_headers(content_type: str | None = None) -> dict[str, str]:
    headers = {
        "authorization": f"Bearer {blob_token()}",
        "x-api-version": _BLOB_API_VERSION,
        "x-vercel-blob-access": blob_access(),
        "x-add-random-suffix": "0",
        "x-allow-overwrite": "1",
    }
    store_id = blob_store_id()
    if store_id:
        headers["x-vercel-blob-store-id"] = store_id
    if content_type:
        headers["x-content-type"] = content_type
    return headers


def _blob_put(pathname: str, payload: bytes, content_type: str, timeout: int = 30) -> None:
    if not blob_enabled():
        return
    response = requests.put(
        f"{_BLOB_API}/?pathname={quote(pathname, safe='')}",
        headers=_blob_headers(content_type),
        data=payload,
        timeout=timeout,
    )
    if not response.ok:
        raise PortalPersistError(_blob_error_detail(response))


def _blob_delete(pathname: str) -> None:
    if not blob_enabled() or not pathname:
        return
    try:
        response = requests.post(
            f"{_BLOB_API}/delete",
            headers={**_blob_headers(), "content-type": "application/json"},
            json={"urls": [pathname]},
            timeout=30,
        )
    except requests.RequestException as exc:
        _log_blob_failure("Portal Blob object was not deleted", exc=exc)
        return
    if not response.ok and response.status_code != 404:
        _log_blob_failure("Portal Blob object was not deleted", response)


def _blob_download_url(pathname: str) -> str:
    store_id = blob_store_id()
    access = blob_access()
    encoded = quote(pathname, safe="/")
    if store_id:
        return f"https://{store_id}.{access}.blob.vercel-storage.com/{encoded}?cache=0"
    return f"{_BLOB_API}/?pathname={quote(pathname, safe='')}"


def _blob_get(pathname: str) -> bytes | None:
    if not blob_enabled():
        return None
    headers = {"authorization": f"Bearer {blob_token()}"}
    store_id = blob_store_id()
    if store_id:
        headers["x-vercel-blob-store-id"] = store_id
    try:
        response = requests.get(_blob_download_url(pathname), headers=headers, timeout=30)
    except requests.RequestException as exc:
        _log_blob_failure("Portal Blob object was not read", exc=exc)
        return None
    if response.status_code == 404:
        return None
    if response.ok:
        return response.content
    _log_blob_failure("Portal Blob object was not read", response)
    try:
        listed = requests.get(
            _BLOB_API,
            headers=_blob_headers(),
            params={"prefix": pathname, "limit": 10},
            timeout=30,
        )
        if listed.ok:
            for blob in listed.json().get("blobs") or []:
                if blob.get("pathname") == pathname and blob.get("url"):
                    fetched = requests.get(
                        f"{blob['url']}{'&' if '?' in blob['url'] else '?'}cache=0",
                        headers=headers,
                        timeout=30,
                    )
                    if fetched.ok:
                        return fetched.content
                    if fetched.status_code != 404:
                        _log_blob_failure("Portal Blob object was not read", fetched)
        elif listed.status_code != 404:
            _log_blob_failure("Portal Blob list failed", listed)
    except (requests.RequestException, ValueError, TypeError) as exc:
        _log_blob_failure("Portal Blob object was not read", exc=exc)
    return None


def _snapshot_digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def persist_snapshot(*, required: bool = False) -> bool:
    global _LAST_SNAPSHOT_HASH
    if not blob_enabled():
        return True
    path = db_path()
    if not path.is_file():
        if required:
            raise PortalPersistError("Portal database file is missing.")
        return False
    try:
        with _LOCK:
            conn = _connect()
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                conn.close()
            payload = path.read_bytes()
            digest = _snapshot_digest(payload)
            if digest == _LAST_SNAPSHOT_HASH:
                return True
            _blob_put(blob_snapshot_path(), payload, "application/vnd.sqlite3")
            _LAST_SNAPSHOT_HASH = digest
            return True
    except PortalPersistError as exc:
        print(f"Portal Blob snapshot was not saved: {exc}.")
        if required:
            raise
        return False
    except Exception as exc:
        detail = _log_blob_failure("Portal Blob snapshot was not saved", exc=exc)
        if required:
            raise PortalPersistError(detail) from exc
        return False


def persist_pdf(report_id: str, payload: bytes) -> None:
    if not blob_enabled():
        return
    try:
        _blob_put(blob_object_path("pdfs", f"{report_id}.pdf"), payload, "application/pdf")
    except Exception as exc:
        if not isinstance(exc, PortalPersistError):
            _log_blob_failure("Portal PDF was not copied to Blob", exc=exc)
        else:
            print(f"Portal PDF was not copied to Blob: {exc}.")


def persist_cover(report_id: str, payload: bytes, mime: str) -> None:
    if not blob_enabled():
        return
    suffix = "png" if mime == "image/png" else "jpg"
    try:
        _blob_put(blob_object_path("covers", f"{report_id}.{suffix}"), payload, mime)
    except Exception as exc:
        if not isinstance(exc, PortalPersistError):
            _log_blob_failure("Portal cover image was not copied to Blob", exc=exc)
        else:
            print(f"Portal cover image was not copied to Blob: {exc}.")


def dispatch_dir() -> Path:
    folder = data_dir() / "dispatch"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def persist_dispatch(report_id: str, payload: dict[str, Any]) -> None:
    """Write per-report delivery outcomes next to the report record."""
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    path = dispatch_dir() / f"{report_id}.json"
    path.write_bytes(raw)
    if not blob_enabled():
        return
    try:
        _blob_put(blob_object_path("dispatch", f"{report_id}.json"), raw, "application/json")
    except Exception as exc:
        if not isinstance(exc, PortalPersistError):
            _log_blob_failure("Portal dispatch record was not copied to Blob", exc=exc)
        else:
            print(f"Portal dispatch record was not copied to Blob: {exc}.")


def read_dispatch(report_id: str) -> dict[str, Any] | None:
    path = dispatch_dir() / f"{report_id}.json"
    raw = path.read_bytes() if path.is_file() else _blob_get(blob_object_path("dispatch", f"{report_id}.json"))
    if not raw:
        return None
    if not path.is_file():
        path.write_bytes(raw)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _drop_local_db_files() -> None:
    folder = data_dir()
    for name in ("portal.db", "portal.db-wal", "portal.db-shm"):
        path = folder / name
        if path.exists():
            path.unlink()


def hydrate_from_blob() -> None:
    global _HYDRATED, _LAST_SNAPSHOT_HASH
    if _HYDRATED or not blob_enabled():
        _HYDRATED = True
        return
    with _LOCK:
        if _HYDRATED:
            return
        path = db_path()
        if not path.is_file() or path.stat().st_size == 0:
            payload = _blob_get(blob_snapshot_path())
            if payload:
                path.write_bytes(payload)
                _LAST_SNAPSHOT_HASH = _snapshot_digest(payload)
        _HYDRATED = True


def _request_already_refreshed() -> bool:
    try:
        from flask import g, has_request_context
    except ImportError:
        return False
    return bool(has_request_context() and getattr(g, "portal_snapshot_refreshed", False))


def _mark_request_refreshed() -> None:
    try:
        from flask import g, has_request_context
    except ImportError:
        return
    if has_request_context():
        g.portal_snapshot_refreshed = True


def refresh_from_blob(*, force: bool = False) -> None:
    """Reload the SQLite snapshot so another serverless instance can see writes."""
    global _HYDRATED, _LAST_SNAPSHOT_HASH, _SCHEMA_READY
    if not blob_enabled():
        return
    if not force and _request_already_refreshed():
        return
    with _LOCK:
        if not force and _request_already_refreshed():
            return
        payload = _blob_get(blob_snapshot_path())
        if not payload:
            _HYDRATED = True
            if not force:
                _mark_request_refreshed()
            return
        digest = _snapshot_digest(payload)
        path = db_path()
        if path.is_file() and _snapshot_digest(path.read_bytes()) == digest:
            _LAST_SNAPSHOT_HASH = digest
            _HYDRATED = True
            if not force:
                _mark_request_refreshed()
            return
        _drop_local_db_files()
        path.write_bytes(payload)
        _LAST_SNAPSHOT_HASH = digest
        _HYDRATED = True
        _SCHEMA_READY = False
        if not force:
            _mark_request_refreshed()


def init_db() -> None:
    global _SCHEMA_READY
    hydrate_from_blob()
    if _SCHEMA_READY and db_path().is_file():
        return
    with _LOCK:
        if _SCHEMA_READY and db_path().is_file():
            return
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    tenant TEXT NOT NULL,
                    email TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    display_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    scope TEXT NOT NULL DEFAULT '',
                    UNIQUE(tenant, email)
                );
                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY,
                    tenant TEXT NOT NULL,
                    title TEXT NOT NULL,
                    region TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    report_date TEXT NOT NULL,
                    headlines TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    status TEXT NOT NULL,
                    notify_subscribers INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    published_at TEXT,
                    created_by TEXT NOT NULL DEFAULT '',
                    briefing_meta TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS subscribers (
                    id TEXT PRIMARY KEY,
                    tenant TEXT NOT NULL,
                    email TEXT NOT NULL,
                    regions TEXT NOT NULL,
                    tiers TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    name TEXT NOT NULL DEFAULT '',
                    UNIQUE(tenant, email)
                );
                CREATE TABLE IF NOT EXISTS tenant_settings (
                    tenant TEXT PRIMARY KEY,
                    bcc_email TEXT NOT NULL DEFAULT '',
                    reply_to_email TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS delivery_logs (
                    id TEXT PRIMARY KEY,
                    tenant TEXT NOT NULL,
                    report_id TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    status TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    recipient_name TEXT NOT NULL DEFAULT '',
                    resend_id TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_reports_tenant_status
                    ON reports(tenant, status, report_date);
                CREATE INDEX IF NOT EXISTS idx_logs_tenant
                    ON delivery_logs(tenant, created_at);
                CREATE INDEX IF NOT EXISTS idx_logs_report
                    ON delivery_logs(report_id, created_at);
                CREATE TABLE IF NOT EXISTS ops_snapshots (
                    tenant TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS portal_records (
                    tenant TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at TEXT NOT NULL,
                    used_at TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS password_reset_events (
                    id TEXT PRIMARY KEY,
                    ip TEXT NOT NULL,
                    email TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_reset_tokens_user
                    ON password_reset_tokens(user_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_reset_events_created
                    ON password_reset_events(created_at);
                CREATE TABLE IF NOT EXISTS library_documents (
                    id TEXT PRIMARY KEY,
                    tenant TEXT NOT NULL,
                    identity_key TEXT NOT NULL,
                    title TEXT NOT NULL,
                    region TEXT NOT NULL,
                    doc_type TEXT NOT NULL,
                    document_date TEXT NOT NULL,
                    client TEXT NOT NULL DEFAULT '',
                    note TEXT NOT NULL DEFAULT '',
                    filename TEXT NOT NULL,
                    content_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL DEFAULT '',
                    blob_path TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    created_by TEXT NOT NULL DEFAULT '',
                    governorate TEXT NOT NULL DEFAULT '',
                    UNIQUE(tenant, identity_key)
                );
                CREATE INDEX IF NOT EXISTS idx_library_tenant_date
                    ON library_documents(tenant, document_date, updated_at);
                CREATE TABLE IF NOT EXISTS library_uploads (
                    id TEXT PRIMARY KEY,
                    tenant TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    chunk_count INTEGER NOT NULL,
                    received TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ops_room_content (
                    tenant TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ops_room_hidden_documents (
                    tenant TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    hidden INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (tenant, document_id)
                );
                CREATE TABLE IF NOT EXISTS ops_room_proposals (
                    tenant TEXT NOT NULL,
                    slug TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (tenant, slug)
                );
                CREATE TABLE IF NOT EXISTS ops_room_clients (
                    tenant TEXT NOT NULL,
                    slug TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (tenant, slug)
                );
                CREATE TABLE IF NOT EXISTS ops_room_viewer_clients (
                    tenant TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    client_slug TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (tenant, user_id)
                );
                CREATE TABLE IF NOT EXISTS governorate_ratings (
                    tenant TEXT NOT NULL,
                    governorate TEXT NOT NULL,
                    rating TEXT NOT NULL,
                    previous TEXT NOT NULL DEFAULT '',
                    reference TEXT NOT NULL DEFAULT '',
                    effective_date TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (tenant, governorate)
                );
                CREATE TABLE IF NOT EXISTS governorate_rating_history (
                    id TEXT PRIMARY KEY,
                    tenant TEXT NOT NULL,
                    governorate TEXT NOT NULL,
                    previous TEXT NOT NULL DEFAULT '',
                    rating TEXT NOT NULL,
                    reference TEXT NOT NULL DEFAULT '',
                    effective_date TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            columns = {row[1] for row in conn.execute("PRAGMA table_info(reports)").fetchall()}
            if "briefing_meta" not in columns:
                conn.execute("ALTER TABLE reports ADD COLUMN briefing_meta TEXT NOT NULL DEFAULT '{}'")
            subscriber_columns = {row[1] for row in conn.execute("PRAGMA table_info(subscribers)").fetchall()}
            if "name" not in subscriber_columns:
                conn.execute("ALTER TABLE subscribers ADD COLUMN name TEXT NOT NULL DEFAULT ''")
            log_columns = {row[1] for row in conn.execute("PRAGMA table_info(delivery_logs)").fetchall()}
            if "recipient_name" not in log_columns:
                conn.execute("ALTER TABLE delivery_logs ADD COLUMN recipient_name TEXT NOT NULL DEFAULT ''")
            if "resend_id" not in log_columns:
                conn.execute("ALTER TABLE delivery_logs ADD COLUMN resend_id TEXT NOT NULL DEFAULT ''")
            user_columns = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
            if "disabled" not in user_columns:
                conn.execute("ALTER TABLE users ADD COLUMN disabled INTEGER NOT NULL DEFAULT 0")
            if "scope" not in user_columns:
                conn.execute("ALTER TABLE users ADD COLUMN scope TEXT NOT NULL DEFAULT ''")
            library_columns = {row[1] for row in conn.execute("PRAGMA table_info(library_documents)").fetchall()}
            if "governorate" not in library_columns:
                conn.execute("ALTER TABLE library_documents ADD COLUMN governorate TEXT NOT NULL DEFAULT ''")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_library_tenant_governorate "
                "ON library_documents(tenant, governorate, document_date)"
            )
            conn.commit()
        finally:
            conn.close()
        _SCHEMA_READY = True


def _row_to_user(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "id": row["id"],
        "tenant": row["tenant"],
        "email": row["email"],
        "password_hash": row["password_hash"],
        "role": row["role"],
        "display_name": row["display_name"],
        "created_at": row["created_at"],
        "disabled": bool(row["disabled"]) if "disabled" in row.keys() else False,
        "scope": str(row["scope"] or "") if "scope" in row.keys() else "",
    }


def _row_to_report(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    try:
        headlines = json.loads(row["headlines"] or "[]")
    except json.JSONDecodeError:
        headlines = []
    if not isinstance(headlines, list):
        headlines = []
    report = {
        "id": row["id"],
        "tenant": row["tenant"],
        "title": row["title"],
        "region": row["region"],
        "tier": row["tier"],
        "report_date": row["report_date"],
        "headlines": [str(item) for item in headlines][:3],
        "filename": row["filename"],
        "status": row["status"],
        "notify_subscribers": bool(row["notify_subscribers"]),
        "created_at": row["created_at"],
        "published_at": row["published_at"],
        "created_by": row["created_by"],
    }
    raw_meta = ""
    try:
        raw_meta = row["briefing_meta"] or "{}"
    except (IndexError, KeyError):
        raw_meta = "{}"
    try:
        meta = json.loads(raw_meta)
    except json.JSONDecodeError:
        meta = {}
    if isinstance(meta, dict):
        for key in (
            "risk_rating",
            "rating_badges",
            "window_label",
            "kpis",
            "movement",
            "watch_72h",
            "access",
            "quick_context",
            "summary",
            "cover_image_mime",
            "from_name",
        ):
            if key in meta and meta[key] not in (None, "", [], {}):
                report[key] = meta[key]
    return report


def _row_to_subscriber(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    try:
        regions = json.loads(row["regions"] or "[]")
    except json.JSONDecodeError:
        regions = []
    try:
        tiers = json.loads(row["tiers"] or "[]")
    except json.JSONDecodeError:
        tiers = []
    name = ""
    try:
        name = str(row["name"] or "").strip()
    except (IndexError, KeyError):
        name = ""
    return {
        "id": row["id"],
        "tenant": row["tenant"],
        "email": row["email"],
        "name": name,
        "regions": regions if isinstance(regions, list) else [],
        "tiers": tiers if isinstance(tiers, list) else [],
        "active": bool(row["active"]),
        "created_at": row["created_at"],
    }


def create_user(
    *,
    tenant: str,
    email: str,
    password_hash: str,
    role: str,
    display_name: str = "",
    scope: str = "",
) -> dict[str, Any]:
    init_db()
    user_id = uuid.uuid4().hex
    now = utc_now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO users (id, tenant, email, password_hash, role, display_name, created_at, scope)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, tenant, email.strip().lower(), password_hash, role, display_name, now, scope or ""),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    user = get_user_by_email(tenant, email)
    assert user is not None
    return user


def upsert_user(
    *,
    tenant: str,
    email: str,
    password_hash: str,
    role: str,
    display_name: str = "",
    overwrite_password: bool = True,
) -> dict[str, Any]:
    existing = get_user_by_email(tenant, email)
    if existing is None and role == "admin":
        existing = get_admin_by_email(email)
    if existing is None:
        return create_user(
            tenant=tenant,
            email=email,
            password_hash=password_hash,
            role=role,
            display_name=display_name,
        )
    init_db()
    next_hash = password_hash if overwrite_password else existing["password_hash"]
    next_name = display_name or existing["display_name"]
    if (
        existing["password_hash"] == next_hash
        and existing["role"] == role
        and existing["display_name"] == next_name
        and existing["tenant"] == tenant
    ):
        return existing
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                UPDATE users
                SET password_hash = ?, role = ?, display_name = ?, tenant = ?
                WHERE id = ?
                """,
                (next_hash, role, next_name, tenant, existing["id"]),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    updated = get_user(existing["id"])
    assert updated is not None
    return updated


def set_user_password(user_id: str, password_hash: str) -> dict[str, Any] | None:
    init_db()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot(required=True)
    return get_user(user_id)


def get_user(user_id: str) -> dict[str, Any] | None:
    init_db()
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    finally:
        conn.close()
    return _row_to_user(row)


def get_user_by_email(tenant: str, email: str) -> dict[str, Any] | None:
    init_db()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE tenant = ? AND email = ?",
            (tenant, email.strip().lower()),
        ).fetchone()
    finally:
        conn.close()
    return _row_to_user(row)


def get_admin_by_email(email: str) -> dict[str, Any] | None:
    init_db()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE role = 'admin' AND email = ? ORDER BY created_at LIMIT 1",
            (email.strip().lower(),),
        ).fetchone()
    finally:
        conn.close()
    return _row_to_user(row)


def list_users(tenant: str | None = None) -> list[dict[str, Any]]:
    init_db()
    conn = _connect()
    try:
        if tenant:
            rows = conn.execute(
                "SELECT * FROM users WHERE tenant = ? OR role = 'admin' ORDER BY email",
                (tenant,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM users ORDER BY tenant, email").fetchall()
    finally:
        conn.close()
    users = []
    for row in rows:
        user = _row_to_user(row)
        if user:
            user.pop("password_hash", None)
            users.append(user)
    return users


def save_pdf(report_id: str, payload: bytes) -> Path:
    if not payload.startswith(PDF_MAGIC):
        raise ValueError("The uploaded file is not a PDF.")
    if len(payload) > portal_config.MAX_PDF_BYTES:
        raise ValueError("The PDF is larger than 15 MB.")
    path = pdf_dir() / f"{report_id}.pdf"
    path.write_bytes(payload)
    persist_pdf(report_id, payload)
    return path


def read_pdf(report_id: str) -> bytes | None:
    path = pdf_dir() / f"{report_id}.pdf"
    if path.is_file():
        return path.read_bytes()
    payload = _blob_get(blob_object_path("pdfs", f"{report_id}.pdf"))
    if payload:
        path.write_bytes(payload)
        return payload
    return None


def _cover_suffix(mime: str) -> str:
    return "png" if str(mime or "").strip().lower() == "image/png" else "jpg"


def save_cover(report_id: str, payload: bytes, mime: str) -> Path:
    suffix = _cover_suffix(mime)
    path = cover_dir() / f"{report_id}.{suffix}"
    path.write_bytes(payload)
    persist_cover(report_id, payload, "image/png" if suffix == "png" else "image/jpeg")
    return path


def read_cover(report_id: str, mime: str = "") -> tuple[bytes, str] | None:
    preferred = _cover_suffix(mime) if mime else ""
    suffixes = [preferred] if preferred else []
    for suffix in ("png", "jpg", "jpeg"):
        if suffix not in suffixes:
            suffixes.append(suffix)
    for suffix in suffixes:
        path = cover_dir() / f"{report_id}.{suffix}"
        if path.is_file():
            detected = "image/png" if suffix == "png" else "image/jpeg"
            return path.read_bytes(), detected
        blob_mime = "image/png" if suffix == "png" else "image/jpeg"
        payload = _blob_get(blob_object_path("covers", f"{report_id}.{suffix}"))
        if payload:
            path.write_bytes(payload)
            return payload, blob_mime
    return None


def create_report(
    record: dict[str, Any],
    pdf_bytes: bytes,
    cover_bytes: bytes | None = None,
    cover_mime: str = "",
) -> dict[str, Any]:
    init_db()
    report_id = record.get("id") or uuid.uuid4().hex
    save_pdf(report_id, pdf_bytes)
    if cover_bytes:
        save_cover(report_id, cover_bytes, cover_mime or "image/jpeg")
    now = utc_now()
    status = record.get("status") or "draft"
    published_at = now if status == "published" else None
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO reports (
                    id, tenant, title, region, tier, report_date, headlines, filename,
                    status, notify_subscribers, created_at, published_at, created_by, briefing_meta
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    record["tenant"],
                    record["title"],
                    record["region"],
                    record["tier"],
                    record["report_date"],
                    json.dumps(record.get("headlines") or [], ensure_ascii=False),
                    record.get("filename") or f"{report_id}.pdf",
                    status,
                    1 if record.get("notify_subscribers") else 0,
                    now,
                    published_at,
                    record.get("created_by") or "",
                    json.dumps(record.get("briefing_meta") or {}, ensure_ascii=False),
                ),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    report = get_report(report_id)
    assert report is not None
    return report


def get_report(report_id: str) -> dict[str, Any] | None:
    init_db()
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    finally:
        conn.close()
    return _row_to_report(row)


def list_reports(
    *,
    tenant: str | None = None,
    region: str | None = None,
    tier: str | None = None,
    status: str | None = None,
    query: str | None = None,
    include_unpublished: bool = False,
    limit: int = 200,
) -> list[dict[str, Any]]:
    init_db()
    clauses = []
    params: list[Any] = []
    if tenant:
        clauses.append("tenant = ?")
        params.append(tenant)
    if region:
        clauses.append("region = ?")
        params.append(region)
    if tier:
        clauses.append("tier = ?")
        params.append(tier)
    if status:
        clauses.append("status = ?")
        params.append(status)
    elif not include_unpublished:
        clauses.append("status = 'published'")
    if query:
        clauses.append("(title LIKE ? OR headlines LIKE ? OR region LIKE ? OR tier LIKE ?)")
        like = f"%{query.strip()}%"
        params.extend([like, like, like, like])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT * FROM reports {where} ORDER BY report_date DESC, created_at DESC LIMIT ?"
    params.append(max(1, min(int(limit), 500)))
    conn = _connect()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    reports = []
    for row in rows:
        item = _row_to_report(row)
        if item:
            reports.append(item)
    return reports


def set_report_status(report_id: str, status: str, notify_subscribers: bool | None = None) -> dict[str, Any] | None:
    init_db()
    report = get_report(report_id)
    if report is None:
        return None
    published_at = report.get("published_at")
    if status == "published" and not published_at:
        published_at = utc_now()
    notify_flag = report["notify_subscribers"] if notify_subscribers is None else bool(notify_subscribers)
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                UPDATE reports
                SET status = ?, published_at = ?, notify_subscribers = ?
                WHERE id = ?
                """,
                (status, published_at, 1 if notify_flag else 0, report_id),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return get_report(report_id)


def clean_subscriber_name(value: object) -> str:
    return " ".join(str(value or "").split())[:80]


def upsert_subscriber(
    *,
    tenant: str,
    email: str,
    regions: list[str],
    tiers: list[str],
    active: bool = True,
    subscriber_id: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    init_db()
    now = utc_now()
    email_key = email.strip().lower()
    with _LOCK:
        conn = _connect()
        try:
            existing = None
            if subscriber_id:
                existing = conn.execute("SELECT * FROM subscribers WHERE id = ?", (subscriber_id,)).fetchone()
            if existing is None:
                existing = conn.execute(
                    "SELECT * FROM subscribers WHERE tenant = ? AND email = ?",
                    (tenant, email_key),
                ).fetchone()
            if existing is None:
                subscriber_id = uuid.uuid4().hex
                conn.execute(
                    """
                    INSERT INTO subscribers (id, tenant, email, regions, tiers, active, created_at, name)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        subscriber_id,
                        tenant,
                        email_key,
                        json.dumps(regions, ensure_ascii=False),
                        json.dumps(tiers, ensure_ascii=False),
                        1 if active else 0,
                        now,
                        clean_subscriber_name(name),
                    ),
                )
            else:
                subscriber_id = existing["id"]
                existing_name = ""
                try:
                    existing_name = str(existing["name"] or "")
                except (IndexError, KeyError):
                    existing_name = ""
                next_name = existing_name if name is None else clean_subscriber_name(name)
                conn.execute(
                    """
                    UPDATE subscribers
                    SET email = ?, regions = ?, tiers = ?, active = ?, tenant = ?, name = ?
                    WHERE id = ?
                    """,
                    (
                        email_key,
                        json.dumps(regions, ensure_ascii=False),
                        json.dumps(tiers, ensure_ascii=False),
                        1 if active else 0,
                        tenant,
                        next_name,
                        subscriber_id,
                    ),
                )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    item = get_subscriber(subscriber_id or "")
    assert item is not None
    return item


def get_subscriber(subscriber_id: str) -> dict[str, Any] | None:
    init_db()
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM subscribers WHERE id = ?", (subscriber_id,)).fetchone()
    finally:
        conn.close()
    return _row_to_subscriber(row)


def list_subscribers(tenant: str | None = None) -> list[dict[str, Any]]:
    init_db()
    conn = _connect()
    try:
        if tenant:
            rows = conn.execute(
                "SELECT * FROM subscribers WHERE tenant = ? ORDER BY email",
                (tenant,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM subscribers ORDER BY tenant, email").fetchall()
    finally:
        conn.close()
    items = []
    for row in rows:
        item = _row_to_subscriber(row)
        if item:
            items.append(item)
    return items


def delete_subscriber(subscriber_id: str) -> bool:
    init_db()
    with _LOCK:
        conn = _connect()
        try:
            cursor = conn.execute("DELETE FROM subscribers WHERE id = ?", (subscriber_id,))
            conn.commit()
            deleted = cursor.rowcount > 0
        finally:
            conn.close()
        persist_snapshot()
    return deleted


def matching_subscribers(tenant: str, region: str, tier: str) -> list[dict[str, Any]]:
    matches = []
    for item in list_subscribers(tenant):
        if not item.get("active"):
            continue
        regions = item.get("regions") or []
        tiers = item.get("tiers") or []
        region_ok = not regions or region in regions
        tier_ok = not tiers or tier in tiers
        if region_ok and tier_ok:
            matches.append(item)
    return matches


def get_tenant_settings(tenant: str) -> dict[str, Any]:
    init_db()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT tenant, bcc_email, reply_to_email, updated_at FROM tenant_settings WHERE tenant = ?",
            (tenant,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return {"tenant": tenant, "bcc_email": "", "reply_to_email": "", "updated_at": ""}
    return {
        "tenant": row["tenant"],
        "bcc_email": row["bcc_email"] or "",
        "reply_to_email": row["reply_to_email"] or "",
        "updated_at": row["updated_at"] or "",
    }


def save_tenant_settings(tenant: str, *, bcc_email: str = "", reply_to_email: str = "") -> dict[str, Any]:
    init_db()
    now = utc_now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO tenant_settings (tenant, bcc_email, reply_to_email, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(tenant) DO UPDATE SET
                    bcc_email = excluded.bcc_email,
                    reply_to_email = excluded.reply_to_email,
                    updated_at = excluded.updated_at
                """,
                (tenant, (bcc_email or "").strip(), (reply_to_email or "").strip(), now),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return get_tenant_settings(tenant)


def _row_to_delivery_log(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    item = dict(row)
    item["recipient_name"] = str(item.get("recipient_name") or "")
    item["resend_id"] = str(item.get("resend_id") or "")
    item["detail"] = str(item.get("detail") or "")
    return item


def add_delivery_log(
    *,
    tenant: str,
    report_id: str,
    recipient: str,
    status: str,
    detail: str = "",
    recipient_name: str = "",
    resend_id: str = "",
) -> dict[str, Any]:
    init_db()
    log_id = uuid.uuid4().hex
    created_at = utc_now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO delivery_logs (
                    id, tenant, report_id, recipient, status, detail, created_at,
                    recipient_name, resend_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    log_id,
                    tenant,
                    report_id,
                    recipient,
                    status,
                    detail[:500],
                    created_at,
                    clean_subscriber_name(recipient_name),
                    str(resend_id or "").strip()[:120],
                ),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return {
        "id": log_id,
        "tenant": tenant,
        "report_id": report_id,
        "recipient": recipient,
        "recipient_name": clean_subscriber_name(recipient_name),
        "status": status,
        "detail": detail[:500],
        "resend_id": str(resend_id or "").strip()[:120],
        "created_at": created_at,
    }


def list_delivery_logs(
    tenant: str | None = None,
    limit: int = 200,
    report_id: str | None = None,
) -> list[dict[str, Any]]:
    init_db()
    clauses = []
    params: list[Any] = []
    if tenant:
        clauses.append("tenant = ?")
        params.append(tenant)
    if report_id:
        clauses.append("report_id = ?")
        params.append(report_id)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    capped = max(1, min(int(limit), 2000))
    conn = _connect()
    try:
        rows = conn.execute(
            f"SELECT * FROM delivery_logs {where} ORDER BY created_at DESC LIMIT ?",
            (*params, capped),
        ).fetchall()
    finally:
        conn.close()
    items = []
    for row in rows:
        item = _row_to_delivery_log(row)
        if item:
            items.append(item)
    return items


def list_delivery_logs_for_reports(report_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {report_id: [] for report_id in report_ids}
    if not report_ids:
        return grouped
    init_db()
    placeholders = ",".join("?" for _ in report_ids)
    conn = _connect()
    try:
        rows = conn.execute(
            f"""
            SELECT * FROM delivery_logs
            WHERE report_id IN ({placeholders})
            ORDER BY created_at ASC
            """,
            tuple(report_ids),
        ).fetchall()
    finally:
        conn.close()
    for row in rows:
        item = _row_to_delivery_log(row)
        if item:
            grouped.setdefault(item["report_id"], []).append(item)
    return grouped


def get_ops_snapshot(tenant: str) -> dict[str, Any] | None:
    init_db()
    slug = (tenant or "").strip().lower()
    if not slug:
        return None
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT payload, updated_at FROM ops_snapshots WHERE tenant = ?",
                (slug,),
            ).fetchone()
        finally:
            conn.close()
    if row is None:
        return None
    try:
        payload = json.loads(row["payload"] or "{}")
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    payload["updated_at"] = payload.get("updated_at") or row["updated_at"]
    return payload


def get_portal_records(tenant: str) -> dict[str, Any] | None:
    init_db()
    slug = (tenant or "").strip().lower()
    if not slug:
        return None
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT payload, updated_at FROM portal_records WHERE tenant = ?",
                (slug,),
            ).fetchone()
        finally:
            conn.close()
    if row is None:
        return None
    try:
        payload = json.loads(row["payload"] or "{}")
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    payload["updated_at"] = payload.get("updated_at") or row["updated_at"]
    return payload


def save_portal_records(tenant: str, payload: dict[str, Any]) -> dict[str, Any]:
    init_db()
    slug = (tenant or "").strip().lower()
    if not slug:
        raise ValueError("A tenant is required.")
    now = utc_now()
    stored = dict(payload)
    stored["tenant"] = slug
    stored["updated_at"] = now
    stored["record_only"] = True
    raw = json.dumps(stored, ensure_ascii=False)
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO portal_records (tenant, payload, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(tenant) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
                """,
                (slug, raw, stored["updated_at"]),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return stored


def save_ops_snapshot(tenant: str, payload: dict[str, Any]) -> dict[str, Any]:
    init_db()
    slug = (tenant or "").strip().lower()
    if not slug:
        raise ValueError("A tenant is required.")
    now = utc_now()
    stored = dict(payload)
    stored["updated_at"] = stored.get("updated_at") or now
    raw = json.dumps(stored, ensure_ascii=False)
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO ops_snapshots (tenant, payload, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(tenant) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
                """,
                (slug, raw, stored["updated_at"]),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return stored


def create_password_reset_token(*, user_id: str, token_hash: str, expires_at: str) -> dict[str, Any]:
    init_db()
    token_id = uuid.uuid4().hex
    now = utc_now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                UPDATE password_reset_tokens
                SET used_at = ?
                WHERE user_id = ? AND used_at IS NULL
                """,
                (now, user_id),
            )
            conn.execute(
                """
                INSERT INTO password_reset_tokens (id, user_id, token_hash, expires_at, used_at, created_at)
                VALUES (?, ?, ?, ?, NULL, ?)
                """,
                (token_id, user_id, token_hash, expires_at, now),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot(required=True)
    return {
        "id": token_id,
        "user_id": user_id,
        "token_hash": token_hash,
        "expires_at": expires_at,
        "used_at": None,
        "created_at": now,
    }


def get_password_reset_token(token_hash: str) -> dict[str, Any] | None:
    init_db()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM password_reset_tokens WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "token_hash": row["token_hash"],
        "expires_at": row["expires_at"],
        "used_at": row["used_at"],
        "created_at": row["created_at"],
    }


def consume_password_reset_token(token_hash: str, now: str | None = None) -> dict[str, Any] | None:
    """Mark a valid unused token as used. Returns the token row, or None."""
    init_db()
    stamp = now or utc_now()
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                """
                SELECT * FROM password_reset_tokens
                WHERE token_hash = ? AND used_at IS NULL AND expires_at > ?
                """,
                (token_hash, stamp),
            ).fetchone()
            if row is None:
                return None
            cursor = conn.execute(
                """
                UPDATE password_reset_tokens
                SET used_at = ?
                WHERE id = ? AND used_at IS NULL AND expires_at > ?
                """,
                (stamp, row["id"], stamp),
            )
            if cursor.rowcount != 1:
                conn.rollback()
                return None
            conn.execute(
                """
                UPDATE password_reset_tokens
                SET used_at = ?
                WHERE user_id = ? AND used_at IS NULL
                """,
                (stamp, row["user_id"]),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot(required=True)
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "token_hash": row["token_hash"],
        "expires_at": row["expires_at"],
        "used_at": stamp,
        "created_at": row["created_at"],
    }


def record_password_reset_event(*, ip: str, email: str) -> None:
    init_db()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO password_reset_events (id, ip, email, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (uuid.uuid4().hex, (ip or "")[:80], (email or "").strip().lower()[:200], utc_now()),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot(required=True)


def count_password_reset_events(*, ip: str = "", email: str = "", since: str) -> int:
    init_db()
    conn = _connect()
    try:
        if ip and email:
            row = conn.execute(
                """
                SELECT COUNT(*) AS n FROM password_reset_events
                WHERE created_at >= ? AND (ip = ? OR email = ?)
                """,
                (since, ip[:80], email.strip().lower()[:200]),
            ).fetchone()
        elif ip:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM password_reset_events WHERE created_at >= ? AND ip = ?",
                (since, ip[:80]),
            ).fetchone()
        elif email:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM password_reset_events WHERE created_at >= ? AND email = ?",
                (since, email.strip().lower()[:200]),
            ).fetchone()
        else:
            return 0
    finally:
        conn.close()
    return int(row["n"] if row is not None else 0)


def library_dir() -> Path:
    folder = data_dir() / "library"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def library_upload_dir() -> Path:
    folder = data_dir() / "library-uploads"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def library_blob_path(document_id: str, suffix: str) -> str:
    clean_suffix = "".join(char for char in str(suffix or "").lower() if char.isalnum()) or "bin"
    return blob_object_path("library", f"{document_id}.{clean_suffix}")


def library_chunk_blob_path(upload_id: str, index: int) -> str:
    return blob_object_path("library-uploads", upload_id, f"{int(index):04d}.part")


def _row_to_library_document(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "id": row["id"],
        "tenant": row["tenant"],
        "identity_key": row["identity_key"],
        "title": row["title"],
        "region": row["region"],
        "doc_type": row["doc_type"],
        "document_date": row["document_date"],
        "client": row["client"] or "",
        "note": row["note"] or "",
        "filename": row["filename"],
        "content_type": row["content_type"],
        "size_bytes": int(row["size_bytes"] or 0),
        "sha256": row["sha256"] or "",
        "blob_path": row["blob_path"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "created_by": row["created_by"] or "",
        "governorate": row["governorate"] if "governorate" in row.keys() else "",
    }


def get_library_document(document_id: str) -> dict[str, Any] | None:
    init_db()
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM library_documents WHERE id = ?", (document_id,)).fetchone()
    finally:
        conn.close()
    return _row_to_library_document(row)


def get_library_document_by_identity(tenant: str, identity_key: str) -> dict[str, Any] | None:
    init_db()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM library_documents WHERE tenant = ? AND identity_key = ?",
            (tenant, identity_key),
        ).fetchone()
    finally:
        conn.close()
    return _row_to_library_document(row)


def list_library_documents(
    *,
    tenant: str,
    region: str | None = None,
    doc_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    query: str | None = None,
    month: str | None = None,
    governorate: str | None = None,
    governorate_match: str | None = None,
    exclude_tagged_governorates: bool = False,
    limit: int = 1000,
    offset: int = 0,
) -> list[dict[str, Any]]:
    init_db()
    clauses = ["tenant = ?"]
    params: list[Any] = [tenant]
    if region:
        clauses.append("region = ?")
        params.append(region)
    if doc_type:
        clauses.append("doc_type = ?")
        params.append(doc_type)
    if governorate:
        clauses.append("governorate = ?")
        params.append(governorate)
    elif governorate_match:
        clauses.append(
            "(governorate = ? OR ((governorate IS NULL OR governorate = '') AND region IN ('Syria', 'Deir ez-Zor')))"
        )
        params.append(governorate_match)
    elif exclude_tagged_governorates:
        clauses.append("(governorate IS NULL OR governorate = '')")
    if date_from:
        clauses.append("document_date >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("document_date <= ?")
        params.append(date_to)
    if month and len(month) >= 7:
        clauses.append("document_date LIKE ?")
        params.append(month[:7] + "%")
    if query:
        like = f"%{query.strip()}%"
        clauses.append(
            "(title LIKE ? OR region LIKE ? OR doc_type LIKE ? OR client LIKE ? OR note LIKE ? OR filename LIKE ?)"
        )
        params.extend([like, like, like, like, like, like])
    sql = (
        "SELECT * FROM library_documents WHERE "
        + " AND ".join(clauses)
        + " ORDER BY document_date DESC, updated_at DESC LIMIT ? OFFSET ?"
    )
    params.append(max(1, min(int(limit), 5000)))
    params.append(max(0, int(offset)))
    conn = _connect()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    documents = []
    for row in rows:
        item = _row_to_library_document(row)
        if item:
            documents.append(item)
    return documents


def save_library_file(document_id: str, suffix: str, payload: bytes, content_type: str) -> str:
    path = library_dir() / f"{document_id}.{suffix}"
    path.write_bytes(payload)
    blob_path = library_blob_path(document_id, suffix)
    if blob_enabled():
        _blob_put(blob_path, payload, content_type, timeout=90)
    return blob_path


def read_library_file(document: dict[str, Any]) -> bytes | None:
    suffix = Path(str(document.get("filename") or "")).suffix.lstrip(".") or "bin"
    path = library_dir() / f"{document['id']}.{suffix}"
    if path.is_file():
        return path.read_bytes()
    blob_path = document.get("blob_path") or library_blob_path(document["id"], suffix)
    payload = _blob_get(blob_path)
    if payload:
        path.write_bytes(payload)
        return payload
    return None


def delete_library_file(document: dict[str, Any]) -> None:
    suffix = Path(str(document.get("filename") or "")).suffix.lstrip(".") or "bin"
    path = library_dir() / f"{document['id']}.{suffix}"
    if path.is_file():
        path.unlink()
    blob_path = document.get("blob_path") or ""
    if blob_path:
        _blob_delete(blob_path)


def upsert_library_document(record: dict[str, Any]) -> dict[str, Any]:
    init_db()
    now = utc_now()
    existing = get_library_document_by_identity(record["tenant"], record["identity_key"])
    document_id = existing["id"] if existing else (record.get("id") or uuid.uuid4().hex)
    created_at = existing["created_at"] if existing else now
    created_by = existing["created_by"] if existing else (record.get("created_by") or "")
    if existing and existing.get("blob_path") and existing.get("blob_path") != record.get("blob_path"):
        delete_library_file(existing)
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO library_documents (
                    id, tenant, identity_key, title, region, doc_type, document_date,
                    client, note, filename, content_type, size_bytes, sha256, blob_path,
                    created_at, updated_at, created_by, governorate
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tenant, identity_key) DO UPDATE SET
                    title = excluded.title,
                    region = excluded.region,
                    doc_type = excluded.doc_type,
                    document_date = excluded.document_date,
                    client = excluded.client,
                    note = excluded.note,
                    filename = excluded.filename,
                    content_type = excluded.content_type,
                    size_bytes = excluded.size_bytes,
                    sha256 = excluded.sha256,
                    blob_path = excluded.blob_path,
                    governorate = excluded.governorate,
                    updated_at = excluded.updated_at
                """,
                (
                    document_id,
                    record["tenant"],
                    record["identity_key"],
                    record["title"],
                    record["region"],
                    record["doc_type"],
                    record["document_date"],
                    record.get("client") or "",
                    record.get("note") or "",
                    record["filename"],
                    record["content_type"],
                    int(record["size_bytes"]),
                    record.get("sha256") or "",
                    record["blob_path"],
                    created_at,
                    now,
                    created_by,
                    record.get("governorate") or "",
                ),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    stored = get_library_document(document_id)
    assert stored is not None
    stored["replaced"] = existing is not None
    return stored


def save_library_upload(upload_id: str, tenant: str, payload: dict[str, Any], chunk_count: int) -> dict[str, Any]:
    init_db()
    now = utc_now()
    raw = json.dumps(payload, ensure_ascii=False)
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO library_uploads (id, tenant, payload, chunk_count, received, created_at)
                VALUES (?, ?, ?, ?, '[]', ?)
                """,
                (upload_id, tenant, raw, int(chunk_count), now),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    stored = get_library_upload(upload_id)
    assert stored is not None
    return stored


def get_library_upload(upload_id: str) -> dict[str, Any] | None:
    init_db()
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM library_uploads WHERE id = ?", (upload_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    try:
        payload = json.loads(row["payload"] or "{}")
    except json.JSONDecodeError:
        payload = {}
    try:
        received = json.loads(row["received"] or "[]")
    except json.JSONDecodeError:
        received = []
    if not isinstance(payload, dict):
        payload = {}
    if not isinstance(received, list):
        received = []
    return {
        "id": row["id"],
        "tenant": row["tenant"],
        "payload": payload,
        "chunk_count": int(row["chunk_count"] or 0),
        "received": [int(item) for item in received if str(item).isdigit() or isinstance(item, int)],
        "created_at": row["created_at"],
    }


def mark_library_chunk_received(upload_id: str, index: int) -> dict[str, Any] | None:
    upload = get_library_upload(upload_id)
    if upload is None:
        return None
    received = sorted(set(upload["received"] + [int(index)]))
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE library_uploads SET received = ? WHERE id = ?",
                (json.dumps(received), upload_id),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return get_library_upload(upload_id)


def save_library_chunk(upload_id: str, index: int, payload: bytes) -> None:
    folder = library_upload_dir() / upload_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{int(index):04d}.part"
    path.write_bytes(payload)
    if blob_enabled():
        _blob_put(library_chunk_blob_path(upload_id, index), payload, "application/octet-stream", timeout=60)


def read_library_chunk(upload_id: str, index: int) -> bytes | None:
    path = library_upload_dir() / upload_id / f"{int(index):04d}.part"
    if path.is_file():
        return path.read_bytes()
    payload = _blob_get(library_chunk_blob_path(upload_id, index))
    if payload:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        return payload
    return None


def delete_library_upload(upload_id: str, chunk_count: int) -> None:
    folder = library_upload_dir() / upload_id
    if folder.is_dir():
        for item in folder.iterdir():
            if item.is_file():
                item.unlink()
        folder.rmdir()
    if blob_enabled():
        for index in range(max(0, int(chunk_count))):
            _blob_delete(library_chunk_blob_path(upload_id, index))
    init_db()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM library_uploads WHERE id = ?", (upload_id,))
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()


def set_user_scope(user_id: str, scope: str) -> dict[str, Any] | None:
    init_db()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE users SET scope = ? WHERE id = ?",
                (scope or "", user_id),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return get_user(user_id)


def set_user_disabled(user_id: str, disabled: bool) -> dict[str, Any] | None:
    init_db()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE users SET disabled = ? WHERE id = ?",
                (1 if disabled else 0, user_id),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return get_user(user_id)


def get_ops_room_content(tenant: str) -> dict[str, Any] | None:
    init_db()
    slug = (tenant or "").strip().lower()
    if not slug:
        return None
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT payload, updated_at FROM ops_room_content WHERE tenant = ?",
                (slug,),
            ).fetchone()
        finally:
            conn.close()
    if row is None:
        return None
    try:
        payload = json.loads(row["payload"] or "{}")
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    payload["updated_at"] = payload.get("updated_at") or row["updated_at"]
    return payload


def save_ops_room_content(tenant: str, payload: dict[str, Any]) -> dict[str, Any]:
    init_db()
    slug = (tenant or "").strip().lower()
    stored = dict(payload)
    stored["updated_at"] = stored.get("updated_at") or utc_now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO ops_room_content (tenant, payload, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(tenant) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
                """,
                (slug, json.dumps(stored, ensure_ascii=False), stored["updated_at"]),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return stored


def hidden_library_ids(tenant: str) -> set[str]:
    init_db()
    slug = (tenant or "").strip().lower()
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT document_id FROM ops_room_hidden_documents WHERE tenant = ? AND hidden = 1",
            (slug,),
        ).fetchall()
    finally:
        conn.close()
    return {str(row["document_id"]) for row in rows}


def set_library_document_hidden(tenant: str, document_id: str, hidden: bool) -> dict[str, Any]:
    init_db()
    slug = (tenant or "").strip().lower()
    now = utc_now()
    with _LOCK:
        conn = _connect()
        try:
            if hidden:
                conn.execute(
                    """
                    INSERT INTO ops_room_hidden_documents (tenant, document_id, hidden, updated_at)
                    VALUES (?, ?, 1, ?)
                    ON CONFLICT(tenant, document_id) DO UPDATE SET hidden = 1, updated_at = excluded.updated_at
                    """,
                    (slug, document_id, now),
                )
            else:
                conn.execute(
                    "DELETE FROM ops_room_hidden_documents WHERE tenant = ? AND document_id = ?",
                    (slug, document_id),
                )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return {"tenant": slug, "document_id": document_id, "hidden": bool(hidden), "updated_at": now}


def list_ops_room_clients(tenant: str) -> list[dict[str, Any]]:
    init_db()
    slug = (tenant or "").strip().lower()
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT payload FROM ops_room_clients WHERE tenant = ? ORDER BY slug",
            (slug,),
        ).fetchall()
    finally:
        conn.close()
    clients = []
    for row in rows:
        try:
            payload = json.loads(row["payload"] or "{}")
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            clients.append(payload)
    return clients


def list_viewer_clients(tenant: str) -> list[dict[str, Any]]:
    init_db()
    slug = (tenant or "").strip().lower()
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT user_id, client_slug, updated_at
            FROM ops_room_viewer_clients
            WHERE tenant = ?
            ORDER BY client_slug, user_id
            """,
            (slug,),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "user_id": str(row["user_id"]),
            "client_slug": str(row["client_slug"]),
            "updated_at": str(row["updated_at"] or ""),
        }
        for row in rows
    ]


def get_viewer_client(tenant: str, user_id: str) -> str:
    init_db()
    slug = (tenant or "").strip().lower()
    key = str(user_id or "").strip()
    if not slug or not key:
        return ""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT client_slug FROM ops_room_viewer_clients WHERE tenant = ? AND user_id = ?",
            (slug, key),
        ).fetchone()
    finally:
        conn.close()
    return str(row["client_slug"] or "") if row else ""


def save_viewer_client(tenant: str, user_id: str, client_slug: str) -> dict[str, Any]:
    init_db()
    slug = (tenant or "").strip().lower()
    key = str(user_id or "").strip()
    client_key = str(client_slug or "").strip().lower()
    now = utc_now()
    with _LOCK:
        conn = _connect()
        try:
            if not client_key:
                conn.execute(
                    "DELETE FROM ops_room_viewer_clients WHERE tenant = ? AND user_id = ?",
                    (slug, key),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO ops_room_viewer_clients (tenant, user_id, client_slug, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(tenant, user_id) DO UPDATE SET
                        client_slug = excluded.client_slug,
                        updated_at = excluded.updated_at
                    """,
                    (slug, key, client_key, now),
                )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return {"user_id": key, "client_slug": client_key, "updated_at": now}


def save_ops_room_client(tenant: str, client: dict[str, Any]) -> dict[str, Any]:
    init_db()
    slug_tenant = (tenant or "").strip().lower()
    client_slug = str(client.get("slug") or "").strip().lower()
    now = utc_now()
    stored = dict(client)
    stored["updated_at"] = now
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO ops_room_clients (tenant, slug, payload, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(tenant, slug) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
                """,
                (slug_tenant, client_slug, json.dumps(stored, ensure_ascii=False), now),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return stored


def delete_ops_room_client(tenant: str, client_slug: str) -> bool:
    init_db()
    with _LOCK:
        conn = _connect()
        try:
            cursor = conn.execute(
                "DELETE FROM ops_room_clients WHERE tenant = ? AND slug = ?",
                ((tenant or "").strip().lower(), (client_slug or "").strip().lower()),
            )
            conn.commit()
            deleted = cursor.rowcount > 0
        finally:
            conn.close()
        if deleted:
            persist_snapshot()
    return deleted


def list_ops_room_proposals(tenant: str) -> list[dict[str, Any]]:
    init_db()
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT payload FROM ops_room_proposals WHERE tenant = ? ORDER BY slug",
            ((tenant or "").strip().lower(),),
        ).fetchall()
    finally:
        conn.close()
    items = []
    for row in rows:
        try:
            payload = json.loads(row["payload"] or "{}")
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            items.append(payload)
    return items


def save_ops_room_proposal(tenant: str, proposal: dict[str, Any]) -> dict[str, Any]:
    init_db()
    now = utc_now()
    stored = dict(proposal)
    stored["updated_at"] = now
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO ops_room_proposals (tenant, slug, payload, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(tenant, slug) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
                """,
                (
                    (tenant or "").strip().lower(),
                    str(stored.get("slug") or "").strip().lower(),
                    json.dumps(stored, ensure_ascii=False),
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        persist_snapshot()
    return stored


def client_logo_dir() -> Path:
    folder = data_dir() / "client-logos"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_client_logo(tenant: str, slug: str, payload: bytes, content_type: str) -> None:
    suffix = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(content_type, "bin")
    path = client_logo_dir() / f"{tenant}-{slug}.{suffix}"
    path.write_bytes(payload)
    if blob_enabled():
        _blob_put(blob_object_path("client-logos", f"{tenant}-{slug}.{suffix}"), payload, content_type, timeout=60)


def read_client_logo(tenant: str, slug: str) -> bytes | None:
    for suffix in ("png", "jpg", "webp"):
        path = client_logo_dir() / f"{tenant}-{slug}.{suffix}"
        if path.is_file():
            return path.read_bytes()
        payload = _blob_get(blob_object_path("client-logos", f"{tenant}-{slug}.{suffix}"))
        if payload:
            path.write_bytes(payload)
            return payload
    return None


def reset_for_tests(folder: Path) -> None:
    """Point the store at a temporary directory. Used by automated tests."""
    global _HYDRATED, _LAST_SNAPSHOT_HASH, _SCHEMA_READY
    os.environ["PORTAL_DATA_DIR"] = str(folder)
    os.environ["PORTAL_STORAGE"] = "local"
    _HYDRATED = False
    _LAST_SNAPSHOT_HASH = ""
    _SCHEMA_READY = False
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("portal.db", "portal.db-wal", "portal.db-shm"):
        path = folder / name
        if path.exists():
            path.unlink()
    pdfs = folder / "pdfs"
    if pdfs.is_dir():
        for item in pdfs.iterdir():
            if item.is_file():
                item.unlink()
    covers = folder / "covers"
    if covers.is_dir():
        for item in covers.iterdir():
            if item.is_file():
                item.unlink()
    dispatch = folder / "dispatch"
    if dispatch.is_dir():
        for item in dispatch.iterdir():
            if item.is_file():
                item.unlink()
    for name in ("library", "library-uploads", "client-logos"):
        target = folder / name
        if target.is_dir():
            for item in target.rglob("*"):
                if item.is_file():
                    item.unlink()
    init_db()
