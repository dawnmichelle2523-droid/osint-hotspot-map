"""SQLite persistence for portal accounts, reports, subscribers, and delivery logs.

The database lives under PORTAL_DATA_DIR when set, otherwise the same writable
data directory the map already uses. PDF bytes are stored in SQLite so a single
snapshot can be copied to Vercel Blob on production.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import analytics_store
from portal import blob
from portal.tenants import STATUSES, normalize_region, normalize_status, normalize_tier
from werkzeug.security import check_password_hash, generate_password_hash

_LOCK = threading.RLock()
_READY_FOR: str | None = None
MAX_PDF_BYTES = 15 * 1024 * 1024


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def reset_for_tests() -> None:
    global _READY_FOR
    with _LOCK:
        _READY_FOR = None


def _connect() -> sqlite3.Connection:
    path = db_path()
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            tenant TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            display_name TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reports (
            id TEXT PRIMARY KEY,
            tenant TEXT NOT NULL,
            title TEXT NOT NULL,
            region TEXT NOT NULL,
            tier TEXT NOT NULL,
            report_date TEXT NOT NULL,
            headlines TEXT NOT NULL,
            status TEXT NOT NULL,
            pdf BLOB NOT NULL,
            pdf_name TEXT,
            created_at TEXT NOT NULL,
            published_at TEXT,
            created_by TEXT
        );
        CREATE TABLE IF NOT EXISTS subscribers (
            id TEXT PRIMARY KEY,
            tenant TEXT NOT NULL,
            email TEXT NOT NULL,
            regions TEXT NOT NULL,
            tiers TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            UNIQUE (tenant, email)
        );
        CREATE TABLE IF NOT EXISTS delivery_logs (
            id TEXT PRIMARY KEY,
            tenant TEXT,
            report_id TEXT,
            recipient TEXT,
            status TEXT NOT NULL,
            detail TEXT,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS reports_tenant_status ON reports (tenant, status, report_date);
        """
    )
    conn.commit()


def _seed_from_env(conn: sqlite3.Connection) -> None:
    admin_email = (os.environ.get("PORTAL_ADMIN_EMAIL") or "").strip().lower()
    admin_password = os.environ.get("PORTAL_ADMIN_PASSWORD") or ""
    if admin_email and admin_password:
        _upsert_user(
            conn,
            email=admin_email,
            password=admin_password,
            role="admin",
            tenant="*",
            display_name=(os.environ.get("PORTAL_ADMIN_NAME") or "Dawn").strip() or "Dawn",
        )
    demo_email = (os.environ.get("PORTAL_DEMO_EMAIL") or "").strip().lower()
    demo_password = os.environ.get("PORTAL_DEMO_PASSWORD") or ""
    demo_tenant = (os.environ.get("PORTAL_DEMO_TENANT") or "emerald").strip().lower() or "emerald"
    if demo_email and demo_password:
        _upsert_user(
            conn,
            email=demo_email,
            password=demo_password,
            role="client",
            tenant=demo_tenant,
            display_name=(os.environ.get("PORTAL_DEMO_NAME") or "Emerald client").strip(),
        )
    conn.commit()


def ensure_ready() -> None:
    global _READY_FOR
    path = db_path()
    marker = str(path)
    with _LOCK:
        if _READY_FOR == marker and path.is_file():
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        if blob.blob_enabled() and not path.is_file():
            blob.download_snapshot(path)
        conn = _connect()
        try:
            _init_schema(conn)
            _seed_from_env(conn)
        finally:
            conn.close()
        _READY_FOR = marker


def persist() -> None:
    if blob.blob_enabled():
        blob.upload_snapshot(db_path())


def _upsert_user(
    conn: sqlite3.Connection,
    *,
    email: str,
    password: str,
    role: str,
    tenant: str,
    display_name: str,
) -> dict[str, Any]:
    existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    password_hash = generate_password_hash(password)
    if existing:
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, role = ?, tenant = ?, display_name = ?
            WHERE email = ?
            """,
            (password_hash, role, tenant, display_name, email),
        )
        user_id = existing["id"]
    else:
        user_id = uuid.uuid4().hex
        conn.execute(
            """
            INSERT INTO users (id, tenant, email, password_hash, role, display_name, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, tenant, email, password_hash, role, display_name, utc_now()),
        )
    return {"id": user_id, "email": email, "role": role, "tenant": tenant, "display_name": display_name}


def upsert_user(*, email: str, password: str, role: str, tenant: str, display_name: str = "") -> dict[str, Any]:
    ensure_ready()
    email = email.strip().lower()
    with _LOCK:
        conn = _connect()
        try:
            user = _upsert_user(
                conn,
                email=email,
                password=password,
                role=role,
                tenant=tenant,
                display_name=display_name or email,
            )
            conn.commit()
        finally:
            conn.close()
        persist()
    return user


def authenticate(email: str, password: str) -> dict[str, Any] | None:
    ensure_ready()
    email = (email or "").strip().lower()
    if not email or not password:
        return None
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    if not check_password_hash(row["password_hash"], password):
        return None
    return _user_public(row)


def get_user(user_id: str) -> dict[str, Any] | None:
    ensure_ready()
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    finally:
        conn.close()
    return _user_public(row) if row else None


def _user_public(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "tenant": row["tenant"],
        "email": row["email"],
        "role": row["role"],
        "display_name": row["display_name"],
    }


def _report_public(row: sqlite3.Row, include_pdf: bool = False) -> dict[str, Any]:
    headlines = json.loads(row["headlines"] or "[]")
    payload = {
        "id": row["id"],
        "tenant": row["tenant"],
        "title": row["title"],
        "region": row["region"],
        "tier": row["tier"],
        "report_date": row["report_date"],
        "headlines": headlines,
        "status": row["status"],
        "pdf_name": row["pdf_name"],
        "created_at": row["created_at"],
        "published_at": row["published_at"],
        "created_by": row["created_by"],
    }
    if include_pdf:
        payload["pdf"] = row["pdf"]
    return payload


def create_report(
    *,
    tenant: str,
    title: str,
    region: str,
    tier: str,
    report_date: str,
    headlines: list[str],
    status: str,
    pdf: bytes,
    pdf_name: str,
    created_by: str,
) -> dict[str, Any]:
    ensure_ready()
    region_n = normalize_region(region)
    tier_n = normalize_tier(tier)
    if not region_n:
        raise ValueError("Unknown region.")
    if not tier_n:
        raise ValueError("Unknown tier.")
    status_n = normalize_status(status)
    if status_n not in STATUSES:
        raise ValueError("Unknown status.")
    if not pdf or not pdf.startswith(b"%PDF"):
        raise ValueError("A PDF file is required.")
    if len(pdf) > MAX_PDF_BYTES:
        raise ValueError("PDF is larger than 15 MB.")
    clean_headlines = [" ".join(str(item or "").split()) for item in headlines][:3]
    while len(clean_headlines) < 3:
        clean_headlines.append("")
    if not any(clean_headlines):
        raise ValueError("Three headline lines are required.")
    report_id = uuid.uuid4().hex
    now = utc_now()
    published_at = now if status_n == "published" else None
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO reports (
                    id, tenant, title, region, tier, report_date, headlines, status,
                    pdf, pdf_name, created_at, published_at, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    tenant,
                    " ".join(title.split()),
                    region_n,
                    tier_n,
                    report_date,
                    json.dumps(clean_headlines, ensure_ascii=False),
                    status_n,
                    pdf,
                    pdf_name or f"{report_id}.pdf",
                    now,
                    published_at,
                    created_by,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        finally:
            conn.close()
        persist()
    return _report_public(row)


def get_report(report_id: str, include_pdf: bool = False) -> dict[str, Any] | None:
    ensure_ready()
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    finally:
        conn.close()
    return _report_public(row, include_pdf=include_pdf) if row else None


def list_reports(
    *,
    tenant: str | None = None,
    status: str | None = None,
    region: str | None = None,
    tier: str | None = None,
    query: str | None = None,
    published_only: bool = False,
) -> list[dict[str, Any]]:
    ensure_ready()
    clauses = ["1=1"]
    args: list[Any] = []
    if tenant:
        clauses.append("tenant = ?")
        args.append(tenant)
    if published_only:
        clauses.append("status = 'published'")
    elif status:
        clauses.append("status = ?")
        args.append(status)
    region_n = normalize_region(region) if region else None
    if region_n:
        clauses.append("region = ?")
        args.append(region_n)
    tier_n = normalize_tier(tier) if tier else None
    if tier_n:
        clauses.append("tier = ?")
        args.append(tier_n)
    sql = f"SELECT * FROM reports WHERE {' AND '.join(clauses)} ORDER BY report_date DESC, created_at DESC"
    conn = _connect()
    try:
        rows = conn.execute(sql, args).fetchall()
    finally:
        conn.close()
    reports = [_report_public(row) for row in rows]
    needle = " ".join((query or "").split()).lower()
    if needle:
        reports = [
            item
            for item in reports
            if needle in item["title"].lower()
            or needle in item["region"].lower()
            or needle in item["tier"].lower()
            or any(needle in line.lower() for line in item["headlines"])
        ]
    return reports


def set_report_status(report_id: str, status: str) -> dict[str, Any] | None:
    ensure_ready()
    status_n = normalize_status(status)
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
            if row is None:
                return None
            published_at = row["published_at"]
            if status_n == "published" and not published_at:
                published_at = utc_now()
            conn.execute(
                "UPDATE reports SET status = ?, published_at = ? WHERE id = ?",
                (status_n, published_at, report_id),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        finally:
            conn.close()
        persist()
    return _report_public(updated)


def upsert_subscriber(
    *,
    tenant: str,
    email: str,
    regions: list[str],
    tiers: list[str],
    active: bool = True,
) -> dict[str, Any]:
    ensure_ready()
    email = email.strip().lower()
    region_list = [item for item in (normalize_region(value) for value in regions) if item]
    tier_list = [item for item in (normalize_tier(value) for value in tiers) if item]
    with _LOCK:
        conn = _connect()
        try:
            existing = conn.execute(
                "SELECT id FROM subscribers WHERE tenant = ? AND email = ?",
                (tenant, email),
            ).fetchone()
            if existing:
                sub_id = existing["id"]
                conn.execute(
                    """
                    UPDATE subscribers
                    SET regions = ?, tiers = ?, active = ?
                    WHERE id = ?
                    """,
                    (json.dumps(region_list), json.dumps(tier_list), 1 if active else 0, sub_id),
                )
            else:
                sub_id = uuid.uuid4().hex
                conn.execute(
                    """
                    INSERT INTO subscribers (id, tenant, email, regions, tiers, active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sub_id,
                        tenant,
                        email,
                        json.dumps(region_list),
                        json.dumps(tier_list),
                        1 if active else 0,
                        utc_now(),
                    ),
                )
            conn.commit()
        finally:
            conn.close()
        persist()
    return get_subscriber(sub_id) or {}


def get_subscriber(sub_id: str) -> dict[str, Any] | None:
    ensure_ready()
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM subscribers WHERE id = ?", (sub_id,)).fetchone()
    finally:
        conn.close()
    return _subscriber_public(row) if row else None


def list_subscribers(tenant: str | None = None) -> list[dict[str, Any]]:
    ensure_ready()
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
    return [_subscriber_public(row) for row in rows]


def delete_subscriber(sub_id: str) -> bool:
    ensure_ready()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM subscribers WHERE id = ?", (sub_id,))
            conn.commit()
            deleted = cur.rowcount > 0
        finally:
            conn.close()
        persist()
    return deleted


def matching_subscribers(tenant: str, region: str, tier: str) -> list[dict[str, Any]]:
    matches = []
    for item in list_subscribers(tenant):
        if not item["active"]:
            continue
        regions = item["regions"]
        tiers = item["tiers"]
        region_ok = not regions or region in regions
        tier_ok = not tiers or tier in tiers
        if region_ok and tier_ok:
            matches.append(item)
    return matches


def _subscriber_public(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "tenant": row["tenant"],
        "email": row["email"],
        "regions": json.loads(row["regions"] or "[]"),
        "tiers": json.loads(row["tiers"] or "[]"),
        "active": bool(row["active"]),
        "created_at": row["created_at"],
    }


def add_delivery_log(
    *,
    tenant: str,
    report_id: str,
    recipient: str,
    status: str,
    detail: str = "",
) -> None:
    ensure_ready()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO delivery_logs (id, tenant, report_id, recipient, status, detail, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (uuid.uuid4().hex, tenant, report_id, recipient, status, detail, utc_now()),
            )
            conn.commit()
        finally:
            conn.close()
        persist()


def list_delivery_logs(limit: int = 100) -> list[dict[str, Any]]:
    ensure_ready()
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM delivery_logs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "id": row["id"],
            "tenant": row["tenant"],
            "report_id": row["report_id"],
            "recipient": row["recipient"],
            "status": row["status"],
            "detail": row["detail"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]
