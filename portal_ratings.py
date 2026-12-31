"""Approved Syria governorate ratings.

A governorate rating changes only when an approved assessment revision is
filed. Desk snapshots, daily briefs, and ordinary ops-room merges can update
incidents and notes, but they cannot raise or lower a governorate rating.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import portal_store
import syria_governorates

RATINGS = ("LOW", "MEDIUM", "HIGH", "EXTREME")
ALIASES = {
    "MODERATE": "MEDIUM",
    "CAUTION": "MEDIUM",
    "ELEVATED": "MEDIUM",
    "SEVERE": "EXTREME",
    "CRITICAL": "EXTREME",
}
RATING_KEYS = ("rating", "rating_reference", "rating_effective_date", "rating_source")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

SCHEMA = """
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


class RatingError(ValueError):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _connect_ready():
    portal_store.init_db()
    conn = portal_store._connect()
    conn.executescript(SCHEMA)
    return conn


def _rows(sql: str, params: tuple = (), *, write: bool = False) -> list[dict[str, Any]]:
    with portal_store._LOCK:
        conn = _connect_ready()
        try:
            rows = [dict(row) for row in conn.execute(sql, params).fetchall()]
            if write:
                conn.commit()
        finally:
            conn.close()
        if write:
            portal_store.persist_snapshot(required=True)
    return rows


def normalize_rating(value: object) -> str:
    word = str(value or "").strip().upper()
    word = ALIASES.get(word, word)
    return word if word in RATINGS else ""


def require_rating(value: object, field: str = "rating") -> str:
    rating = normalize_rating(value)
    if not rating:
        raise RatingError(f"{field} must be LOW, MEDIUM, HIGH or EXTREME.")
    return rating


def require_date(value: object) -> str:
    text = str(value or "").strip()
    try:
        stamp = datetime.strptime(text, "%Y-%m-%d")
    except ValueError as exc:
        raise RatingError("effective_date must be YYYY-MM-DD.") from exc
    return stamp.strftime("%Y-%m-%d")


def format_day(value: object) -> str:
    text = str(value or "").strip()
    try:
        stamp = datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return text
    return f"{stamp.day} {MONTHS[stamp.month - 1]} {stamp.year}"


def source_label(reference: object, effective_date: object) -> str:
    ref = str(reference or "").strip()
    day = format_day(effective_date)
    if ref and day:
        return f"{ref}, {day}"
    return ref or day


def _public_row(row: dict[str, Any]) -> dict[str, Any]:
    governorate_id = row.get("governorate") or ""
    reference = row.get("reference") or ""
    effective_date = row.get("effective_date") or ""
    return {
        "governorate": governorate_id,
        "name": syria_governorates.governorate_name(governorate_id),
        "rating": row.get("rating") or "",
        "previous": row.get("previous") or "",
        "reference": reference,
        "effective_date": effective_date,
        "rating_source": source_label(reference, effective_date),
        "source": row.get("source") or "",
        "updated_at": row.get("updated_at") or row.get("created_at") or "",
    }


def current_map(tenant: str) -> dict[str, dict[str, Any]]:
    ensure_baseline(tenant)
    rows = _rows(
        "SELECT * FROM governorate_ratings WHERE tenant = ? ORDER BY governorate",
        ((tenant or "emerald").strip().lower() or "emerald",),
    )
    return {row["governorate"]: row for row in rows}


def current(tenant: str) -> list[dict[str, Any]]:
    filed = current_map(tenant)
    result = []
    for governorate_id in syria_governorates.ORDER:
        row = filed.get(governorate_id)
        if row:
            result.append(_public_row(row))
        else:
            result.append(
                {
                    "governorate": governorate_id,
                    "name": syria_governorates.governorate_name(governorate_id),
                    "rating": "",
                    "previous": "",
                    "reference": "",
                    "effective_date": "",
                    "rating_source": "",
                    "source": "",
                    "updated_at": "",
                }
            )
    return result


def history(tenant: str, governorate: str = "") -> list[dict[str, Any]]:
    slug = (tenant or "emerald").strip().lower() or "emerald"
    sql = "SELECT * FROM governorate_rating_history WHERE tenant = ?"
    params: tuple = (slug,)
    governorate_id = syria_governorates.normalize_governorate(governorate) if governorate else ""
    if governorate:
        if not governorate_id:
            raise RatingError("governorate must be one of Syria's 14 governorates.")
        sql += " AND governorate = ?"
        params += (governorate_id,)
    rows = _rows(sql + " ORDER BY created_at DESC, rowid DESC LIMIT 200", params)
    return [_public_row(row) for row in rows]


def _stored_syria_ratings(tenant: str) -> dict[str, str]:
    import portal_ops_room

    content = portal_store.get_ops_room_content(tenant) or {}
    syria = ((content.get("areas") or {}).get("syria") or {}) if isinstance(content, dict) else {}
    cleaned = portal_ops_room._clean_governorates(syria if isinstance(syria, dict) else {})
    ratings = {}
    for governorate_id, row in cleaned.items():
        rating = normalize_rating((row or {}).get("rating"))
        if rating:
            ratings[governorate_id] = rating
    return ratings


def ensure_baseline(tenant: str) -> None:
    """Adopt the ratings already stored in the operations room, once."""
    slug = (tenant or "emerald").strip().lower() or "emerald"
    existing = _rows("SELECT governorate FROM governorate_ratings WHERE tenant = ? LIMIT 1", (slug,))
    if existing:
        return
    ratings = _stored_syria_ratings(slug)
    if not ratings:
        return
    now = portal_store.utc_now()
    with portal_store._LOCK:
        conn = _connect_ready()
        try:
            already = conn.execute(
                "SELECT governorate FROM governorate_ratings WHERE tenant = ? LIMIT 1",
                (slug,),
            ).fetchone()
            if already:
                return
            for governorate_id, rating in ratings.items():
                conn.execute(
                    """
                    INSERT INTO governorate_ratings
                    (tenant, governorate, rating, previous, reference, effective_date, source, updated_at)
                    VALUES (?, ?, ?, '', '', '', 'baseline', ?)
                    """,
                    (slug, governorate_id, rating, now),
                )
                conn.execute(
                    """
                    INSERT INTO governorate_rating_history
                    (id, tenant, governorate, previous, rating, reference, effective_date, source, created_at)
                    VALUES (?, ?, ?, '', ?, '', '', 'baseline', ?)
                    """,
                    (uuid.uuid4().hex, slug, governorate_id, rating, now),
                )
            conn.commit()
        finally:
            conn.close()
        portal_store.persist_snapshot(required=True)


def apply_area(area: dict[str, Any] | None, tenant: str) -> dict[str, Any]:
    """Write the current approved ratings onto one Syria area payload."""
    payload = dict(area or {})
    filed = current_map(tenant)
    governorates = {
        key: dict(value) for key, value in (payload.get("governorates") or {}).items() if isinstance(value, dict)
    }
    for governorate_id, row in filed.items():
        target = governorates.setdefault(
            governorate_id,
            {"id": governorate_id, "name": syria_governorates.governorate_name(governorate_id)},
        )
        target["rating"] = row["rating"]
        if row.get("reference"):
            target["rating_reference"] = row["reference"]
        else:
            target.pop("rating_reference", None)
        if row.get("effective_date"):
            target["rating_effective_date"] = row["effective_date"]
        else:
            target.pop("rating_effective_date", None)
        label = source_label(row.get("reference"), row.get("effective_date"))
        if label:
            target["rating_source"] = label
        else:
            target.pop("rating_source", None)
        governorates[governorate_id] = target
    for governorate_id, target in governorates.items():
        if governorate_id in filed:
            continue
        target.pop("rating", None)
        for key in RATING_KEYS[1:]:
            target.pop(key, None)
    payload["governorates"] = governorates
    for key, name_key in (("ratings", "place"), ("places", "name")):
        rows = []
        seen = set()
        for item in payload.get(key) or []:
            if not isinstance(item, dict):
                continue
            copied = dict(item)
            governorate_id = syria_governorates.normalize_governorate(
                copied.get(name_key) or copied.get("place") or copied.get("name")
            )
            if governorate_id:
                seen.add(governorate_id)
                approved = filed.get(governorate_id)
                if approved:
                    copied["rating"] = approved["rating"]
                else:
                    copied.pop("rating", None)
            rows.append(copied)
        if key == "ratings":
            for governorate_id in syria_governorates.ORDER:
                approved = filed.get(governorate_id)
                if not approved or governorate_id in seen:
                    continue
                rows.append(
                    {
                        "place": syria_governorates.governorate_name(governorate_id),
                        "rating": approved["rating"],
                        "change": "",
                        "source": source_label(approved.get("reference"), approved.get("effective_date")),
                    }
                )
        payload[key] = rows
    return payload


def apply_areas(areas: dict[str, Any] | None, tenant: str) -> dict[str, Any]:
    payload = dict(areas or {})
    syria = payload.get("syria")
    if isinstance(syria, dict):
        payload["syria"] = apply_area(syria, tenant)
    return payload


def keep_stored_ratings(cleaned: dict[str, Any], previous: dict[str, Any] | None) -> None:
    """Drop rating changes posted through an ordinary ops-room merge."""
    prior = previous.get("governorates") if isinstance((previous or {}).get("governorates"), dict) else {}
    current_rows = cleaned.get("governorates") if isinstance(cleaned.get("governorates"), dict) else {}
    kept: dict[str, Any] = {}
    ids = set(prior) | set(current_rows)
    for governorate_id in ids:
        row = dict(current_rows.get(governorate_id) or {"id": governorate_id, "name": syria_governorates.governorate_name(governorate_id)})
        old = prior.get(governorate_id) if isinstance(prior.get(governorate_id), dict) else {}
        for key in RATING_KEYS:
            if old.get(key):
                row[key] = old[key]
            else:
                row.pop(key, None)
        kept[governorate_id] = row
    cleaned["governorates"] = kept
    for key, name_key in (("ratings", "place"), ("places", "name")):
        restored = []
        previous_rows = {
            syria_governorates.normalize_governorate(item.get(name_key) or item.get("place") or item.get("name")): item
            for item in ((previous or {}).get(key) or [])
            if isinstance(item, dict)
        }
        for item in cleaned.get(key) or []:
            if not isinstance(item, dict):
                continue
            copied = dict(item)
            governorate_id = syria_governorates.normalize_governorate(
                copied.get(name_key) or copied.get("place") or copied.get("name")
            )
            if governorate_id:
                old = previous_rows.get(governorate_id) or {}
                if old.get("rating"):
                    copied["rating"] = old["rating"]
                else:
                    copied.pop("rating", None)
            restored.append(copied)
        cleaned[key] = restored


def sync_stored_content(tenant: str, content: dict[str, Any]) -> dict[str, Any]:
    stored = dict(content or {})
    areas = dict(stored.get("areas") or {})
    syria = areas.get("syria")
    if isinstance(syria, dict):
        areas["syria"] = apply_area(syria, tenant)
        stored["areas"] = areas
    return stored


def _updates_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if isinstance(payload.get("ratings"), list):
        rows = payload.get("ratings") or []
    else:
        rows = [payload]
    updates = []
    default_reference = payload.get("reference")
    default_date = payload.get("effective_date") or payload.get("issued")
    for item in rows:
        if not isinstance(item, dict):
            raise RatingError("Each rating update must be a JSON object.")
        governorate_id = syria_governorates.normalize_governorate(item.get("governorate") or item.get("id") or item.get("name"))
        if not governorate_id:
            raise RatingError("governorate must be one of Syria's 14 governorates.")
        reference = str(item.get("reference") or default_reference or "").strip()
        if not reference:
            raise RatingError("reference is required, for example ESS-TRA-SYR-001 Rev 3.2.")
        updates.append(
            {
                "governorate": governorate_id,
                "rating": require_rating(item.get("rating")),
                "reference": reference[:120],
                "effective_date": require_date(item.get("effective_date") or item.get("issued") or default_date),
            }
        )
    if not updates:
        raise RatingError("At least one governorate rating is required.")
    return updates


def approve(payload: dict[str, Any], tenant: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise RatingError("The rating body must be a JSON object.")
    slug = (tenant or payload.get("tenant") or "emerald").strip().lower() or "emerald"
    ensure_baseline(slug)
    updates = _updates_from_payload(payload)
    now = portal_store.utc_now()
    written = []
    with portal_store._LOCK:
        conn = _connect_ready()
        try:
            for item in updates:
                current_row = conn.execute(
                    "SELECT rating FROM governorate_ratings WHERE tenant = ? AND governorate = ?",
                    (slug, item["governorate"]),
                ).fetchone()
                previous = current_row["rating"] if current_row else ""
                conn.execute(
                    """
                    INSERT INTO governorate_ratings
                    (tenant, governorate, rating, previous, reference, effective_date, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'approved', ?)
                    ON CONFLICT(tenant, governorate) DO UPDATE SET
                        previous = excluded.previous,
                        rating = excluded.rating,
                        reference = excluded.reference,
                        effective_date = excluded.effective_date,
                        source = excluded.source,
                        updated_at = excluded.updated_at
                    """,
                    (
                        slug,
                        item["governorate"],
                        item["rating"],
                        previous,
                        item["reference"],
                        item["effective_date"],
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO governorate_rating_history
                    (id, tenant, governorate, previous, rating, reference, effective_date, source, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'approved', ?)
                    """,
                    (
                        uuid.uuid4().hex,
                        slug,
                        item["governorate"],
                        previous,
                        item["rating"],
                        item["reference"],
                        item["effective_date"],
                        now,
                    ),
                )
                written.append(item["governorate"])
            conn.commit()
        finally:
            conn.close()
        portal_store.persist_snapshot(required=True)
    content = portal_store.get_ops_room_content(slug)
    if content:
        portal_store.save_ops_room_content(slug, sync_stored_content(slug, content))
    return {
        "ok": True,
        "tenant": slug,
        "updated": written,
        "ratings": current(slug),
        "history": history(slug),
    }
