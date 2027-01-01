"""Derived operations-room home features.

Executive counts, rating-change history, daily-count markers, desk and live
timestamps, flash alerts, and viewer-to-client scoping. All figures come from
stored ops-room data, the desk snapshot, the live feed poll, or the report
library. Nothing is invented when those sources are empty.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import portal_clients
import portal_ops
import portal_ops_room
import portal_ratings
import portal_store

RATING_ORDER = ("EXTREME", "HIGH", "MEDIUM", "LOW")
DESK_STALE_AFTER = timedelta(hours=24)
HOME_AREAS = portal_ops.AREA_IDS
INACTIVE_TRIGGER = ("resolved", "stood down", "inactive", "closed", "cleared", "cancelled", "canceled")
PLACEHOLDER_TRIGGER = ("example tripwire", "example")
AREA_REPORT_ALIASES = {
    "syria": ("syria", "syr", "al-hasakah", "al hasakah"),
    "dez": ("deir ez-zor", "deir ezzor", "deir ez zor", "deirez-zor", "dez"),
    "me": ("middle east", "me", "levant", "gulf"),
    "iraq": ("iraq", "irq"),
    "sudan": ("sudan", "sdn"),
    "mali": (
        "mali & côte d'ivoire",
        "mali & cote d'ivoire",
        "mali and cote d'ivoire",
        "mali and côte d'ivoire",
        "mali",
        "côte d'ivoire",
        "cote d'ivoire",
        "zégoua jcbp",
        "zegoua jcbp",
        "zegoua",
    ),
    "saudi": ("saudi arabia", "saudi", "ksa", "kingdom of saudi arabia"),
    "cuba": ("cuba", "cub"),
    "lebanon": ("lebanon", "lbn"),
    "uganda": ("uganda", "uga", "ug"),
    "kenya": ("kenya", "kenyan", "ke"),
    "ethiopia": ("ethiopia", "et", "ethiopian", "eth"),
    "cameroon": ("cameroon", "cm", "cameroonian", "cameroun", "cmr"),
    "cotedivoire": ("cotedivoire", "ivory coast", "ci", "ivorian", "civ"),
    "senegal": ("senegal", "sn", "senegalese", "sénégal", "sen"),
    "madagascar": ("madagascar", "mg", "malagasy", "mdg"),
    "egypt": ("egypt", "eg", "egyptian", "egy"),
    "nigeria": ("nigeria", "ng", "nigerian", "nga"),
    "benin": ("benin", "bj", "beninese", "bénin", "ben"),
    "rwanda": ("rwanda", "rw", "rwandan", "rwandese", "rwa"),
    "ukraine": ("ukraine", "ukrainian", "ua", "ukr"),
    "iran": ("iran", "iranian", "ir", "irn"),
    "israel": ("israel", "israeli", "il", "isr"),
    "hormuz": ("strait of hormuz", "hormuz", "persian gulf", "gulf of oman"),
}


class HomeError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _text(value: object, limit: int = 160) -> str:
    return portal_ops_room._text(value, limit)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def format_hhmm_uk(moment: datetime | None) -> str:
    if moment is None:
        return ""
    return moment.astimezone(portal_ops.UK).strftime("%H:%M") + " UK"


def daily_count_series(area: dict[str, Any] | None) -> list[float]:
    source = area if isinstance(area, dict) else {}
    for key in ("daily_counts", "trend_days", "trend"):
        rows = source.get(key) or []
        values: list[float] = []
        if not isinstance(rows, list):
            continue
        for item in rows:
            if not isinstance(item, dict):
                continue
            try:
                values.append(float(item.get("value")))
            except (TypeError, ValueError):
                continue
        if values:
            return values
    return []


def change_marker(area: dict[str, Any] | None) -> dict[str, Any]:
    values = daily_count_series(area)
    if len(values) < 2:
        return {
            "marker": "",
            "label": "No daily counts filed",
            "latest": None,
            "average": None,
            "days": len(values),
        }
    window = values[-7:]
    latest = window[-1]
    average = sum(window) / len(window)
    if latest > average:
        marker = "up"
        label = "Up versus 7-day average"
    elif latest < average:
        marker = "down"
        label = "Down versus 7-day average"
    else:
        marker = "steady"
        label = "Steady versus 7-day average"
    return {
        "marker": marker,
        "label": label,
        "latest": latest,
        "average": round(average, 2),
        "days": len(window),
    }


def parse_any_stamp(value: object) -> datetime | None:
    stamp = portal_ops.parse_stamp(value)
    if stamp is not None:
        return stamp
    text = _text(value, 48)
    if not text:
        return None
    cleaned = text.replace(" UK", "").replace(" uk", "").strip()
    for fmt in ("%d %b %Y, %H:%M", "%d %B %Y, %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            moment = datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
        return moment.replace(tzinfo=portal_ops.UK).astimezone(timezone.utc)
    return None


def live_snapshot_stamp(live: dict[str, Any] | None, *, area_id: str = "") -> datetime | None:
    payload = live if isinstance(live, dict) else {}
    by_area = payload.get("by_area") if isinstance(payload.get("by_area"), dict) else {}
    area_live = by_area.get(area_id) if area_id and isinstance(by_area.get(area_id), dict) else {}
    summaries = payload.get("summaries") if isinstance(payload.get("summaries"), dict) else {}
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    candidates = [
        area_live.get("last_polled_at"),
        area_live.get("last_checked_at"),
        area_live.get("updated_at"),
        area_live.get("last_checked_uk"),
        payload.get("last_polled_at"),
        payload.get("last_checked_at"),
        payload.get("generated_at"),
        payload.get("updated_at"),
        payload.get("snapshot_at"),
        summaries.get("updated_at"),
        summary.get("updated_at"),
        payload.get("last_polled_at_uk"),
        payload.get("last_checked_uk"),
    ]
    for value in candidates:
        stamp = parse_any_stamp(value)
        if stamp is not None:
            return stamp
    return None


def area_freshness(
    area: dict[str, Any] | None,
    live: dict[str, Any] | None,
    *,
    fallback: object = "",
    area_id: str = "",
    snapshot_stamp: object = "",
) -> dict[str, Any]:
    source = area if isinstance(area, dict) else {}
    live_payload = live if isinstance(live, dict) else {}
    desk_stamp = parse_any_stamp(source.get("updated_at") or fallback)
    live_stamp = (
        parse_any_stamp(source.get("live_updated_at") or source.get("last_live_at") or source.get("live_feed_at"))
        or live_snapshot_stamp(live_payload, area_id=area_id or _text(source.get("id"), 40))
        or parse_any_stamp(snapshot_stamp)
    )
    desk_stale = bool(desk_stamp and (_now() - desk_stamp) > DESK_STALE_AFTER)
    return {
        "desk_verified_at": desk_stamp.strftime("%Y-%m-%dT%H:%M:%SZ") if desk_stamp else "",
        "desk_verified_uk": format_hhmm_uk(desk_stamp),
        "desk_verified_label": ("Desk verified " + format_hhmm_uk(desk_stamp)) if desk_stamp else "Desk verified time not filed",
        "live_feed_at": live_stamp.strftime("%Y-%m-%dT%H:%M:%SZ") if live_stamp else "",
        "live_feed_uk": format_hhmm_uk(live_stamp),
        "live_feed_label": ("Live feed " + format_hhmm_uk(live_stamp)) if live_stamp else "Live feed time not available",
        "desk_stale": desk_stale,
        "desk_stale_label": "Desk data is older than 24 hours" if desk_stale else "",
    }


def _history_changes(area_id: str, area: dict[str, Any], since: datetime) -> list[dict[str, Any]]:
    changes = []
    for item in area.get("rating_history") or []:
        if not isinstance(item, dict):
            continue
        stamp = portal_ops.parse_stamp(item.get("at"))
        rating = portal_ops_room.map_rating(item.get("rating"))
        previous = portal_ops_room.map_rating(item.get("previous"))
        if stamp is None or stamp < since or not rating:
            continue
        if not previous or previous == rating:
            continue
        changes.append(
            {
                "area": area_id,
                "name": portal_ops.AREA_NAMES.get(area_id, area_id),
                "previous": previous,
                "rating": rating,
                "at": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "at_uk": format_hhmm_uk(stamp),
                "note": portal_ops_room.sanitize_text(item.get("note"), 160),
            }
        )
    return changes


def active_tripwires(areas: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for area_id in HOME_AREAS:
        area = areas.get(area_id) if isinstance(areas.get(area_id), dict) else {}
        for item in area.get("triggers") or []:
            if not isinstance(item, dict):
                continue
            trigger = portal_ops_room.sanitize_text(item.get("trigger"), 240)
            if not trigger or trigger.strip().lower() in PLACEHOLDER_TRIGGER:
                continue
            place = portal_ops_room.sanitize_text(item.get("place"), 160)
            if place.strip().lower() in PLACEHOLDER_TRIGGER and trigger.strip().lower() in PLACEHOLDER_TRIGGER:
                continue
            status = portal_ops_room.sanitize_text(item.get("status"), 80)
            status_key = status.lower()
            if any(token in status_key for token in INACTIVE_TRIGGER):
                continue
            rows.append(
                {
                    "area": area_id,
                    "name": portal_ops.AREA_NAMES.get(area_id, area_id),
                    "place": place,
                    "trigger": trigger,
                    "status": status or "Active",
                }
            )
    return rows


def executive_summary(areas: dict[str, Any] | None, *, wanted: list[str] | None = None) -> dict[str, Any]:
    source = areas if isinstance(areas, dict) else {}
    ids = [area_id for area_id in (wanted or list(HOME_AREAS)) if area_id in HOME_AREAS]
    counts = {rating: 0 for rating in RATING_ORDER}
    rated = []
    for area_id in ids:
        area = source.get(area_id) if isinstance(source.get(area_id), dict) else {}
        rating = portal_ops_room.map_rating(area.get("rating"))
        if rating in counts:
            counts[rating] += 1
            rated.append({"id": area_id, "name": portal_ops.AREA_NAMES[area_id], "rating": rating})
    since = _now() - timedelta(hours=24)
    changes = []
    for area_id in ids:
        area = source.get(area_id) if isinstance(source.get(area_id), dict) else {}
        changes.extend(_history_changes(area_id, area, since))
    changes.sort(key=lambda item: item.get("at") or "", reverse=True)
    tripwires = active_tripwires({area_id: source.get(area_id) or {} for area_id in ids})
    return {
        "counts": counts,
        "rated": rated,
        "changes": changes,
        "change_count": len(changes),
        "tripwires": tripwires,
        "tripwire_count": len(tripwires),
    }


def _public_doc(item: dict[str, Any] | None, *, label: str) -> dict[str, Any]:
    if not item:
        return {
            "issued": False,
            "daily_issued": False,
            "label": label,
            "id": "",
            "title": "",
            "doc_type": "",
            "document_date": "",
            "open_path": "",
        }
    return {
        "issued": True,
        "daily_issued": _text(item.get("doc_type"), 40).lower() == "daily",
        "label": label,
        "id": item.get("id"),
        "title": item.get("title") or "",
        "doc_type": item.get("doc_type") or "",
        "document_date": item.get("document_date") or "",
        "open_path": item.get("open_path") or f"/operations/reports/{item.get('id')}",
        "region": item.get("region") or "",
        "client": item.get("client") or "",
    }


def featured_client_reports(client: dict[str, Any] | None, documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Front-and-centre PDFs for a client home, using only library documents."""
    if not client:
        return []
    featured = []
    area_ids = []
    for area in client.get("areas") or []:
        area_id = portal_clients.AREA_IDS.get(str(area).lower()) or portal_ops._area_id(area)
        if area_id and area_id not in area_ids:
            area_ids.append(area_id)
    for area_id in area_ids:
        daily = latest_pdf_for_area(area_id, documents)
        if daily and daily.get("daily_issued") and daily.get("open_path"):
            row = dict(daily)
            row["feature"] = "daily"
            row["area"] = area_id
            row["heading"] = portal_ops.AREA_NAMES.get(area_id, area_id) + " Daily Brief"
            featured.append(row)
    forecasts = [
        item
        for item in documents
        if _text(item.get("doc_type"), 40).lower() == "forecast"
        and portal_clients.client_matches(item.get("client") or "", client)
    ]
    if forecasts:
        row = _public_doc(forecasts[0], label="Open latest PDF")
        row["feature"] = "forecast"
        row["heading"] = (client.get("name") or "Client") + " weekly forecast"
        featured.append(row)
    return featured


def _region_key(value: object) -> str:
    text = _text(value, 80).lower().replace("’", "'").replace("`", "'")
    return (
        text.replace("ô", "o")
        .replace("é", "e")
        .replace("è", "e")
        .replace("ê", "e")
    )


def area_report_aliases(area_id: str) -> set[str]:
    name = portal_ops.AREA_NAMES.get(area_id, "")
    aliases = {_region_key(name), _region_key(area_id)}
    aliases.update(_region_key(item) for item in AREA_REPORT_ALIASES.get(area_id, ()))
    return {item for item in aliases if item}


def document_matches_area(item: dict[str, Any], area_id: str) -> bool:
    governorate = str(item.get("governorate") or "").strip().lower()
    if governorate:
        if area_id == "dez":
            return governorate == "deir-ez-zor"
        if area_id == "syria":
            return False
        return False
    aliases = area_report_aliases(area_id)
    values = [item.get("region"), item.get("country"), item.get("area"), item.get("area_id")]
    regions = item.get("regions")
    if isinstance(regions, list):
        values.extend(regions)
    for value in values:
        key = _region_key(value)
        if key and key in aliases:
            return True
    name = portal_ops.AREA_NAMES.get(area_id, "")
    return bool(name) and portal_clients.area_matches(item.get("region") or "", [name])


def latest_pdf_for_area(area_id: str, documents: list[dict[str, Any]]) -> dict[str, Any] | None:
    matches = [item for item in documents if isinstance(item, dict) and document_matches_area(item, area_id)]
    daily = [item for item in matches if _text(item.get("doc_type"), 40).lower() == "daily"]
    fallback_types = {"weekly", "monthly", "risk assessment", "situation report", "forecast", "other"}
    fallback = [item for item in matches if _text(item.get("doc_type"), 40).lower() in fallback_types]
    chosen = (daily or fallback or [None])[0]
    if not chosen:
        return {
            "issued": False,
            "daily_issued": False,
            "label": "Daily brief not yet issued",
            "id": "",
            "title": "",
            "doc_type": "",
            "document_date": "",
            "open_path": "",
        }
    daily_issued = bool(daily)
    return {
        "issued": True,
        "daily_issued": daily_issued,
        "label": "Open latest PDF" if daily_issued else "Open latest report",
        "id": chosen.get("id"),
        "title": chosen.get("title") or "",
        "doc_type": chosen.get("doc_type") or "",
        "document_date": chosen.get("document_date") or "",
        "open_path": chosen.get("open_path") or f"/operations/reports/{chosen.get('id')}",
        "fallback": not daily_issued,
    }


def attach_area_features(
    areas: dict[str, Any],
    *,
    live: dict[str, Any] | None,
    documents: list[dict[str, Any]],
    fallback_stamp: object = "",
) -> dict[str, Any]:
    filled = dict(areas or {})
    area_ids = [area_id for area_id in filled.keys() if area_id in HOME_AREAS] or list(HOME_AREAS)
    for area_id in area_ids:
        area = dict(filled.get(area_id) or {})
        area["latest_pdf"] = latest_pdf_for_area(area_id, documents)
        marker = change_marker(area)
        if not (area["latest_pdf"] or {}).get("daily_issued") and not marker.get("marker"):
            marker = {
                "marker": "",
                "label": "Daily brief not yet issued",
                "latest": None,
                "average": None,
                "days": marker.get("days") or 0,
            }
        area["change"] = marker
        area["freshness"] = area_freshness(
            area,
            live,
            fallback=area.get("updated_at") or fallback_stamp,
            area_id=area_id,
            snapshot_stamp=fallback_stamp,
        )
        filled[area_id] = area
    return filled


def clean_flash_alert(raw: object, *, existing: dict[str, Any] | None = None) -> dict[str, Any] | None:
    source = raw if isinstance(raw, dict) else {}
    previous = existing if isinstance(existing, dict) else {}
    title = portal_ops_room.sanitize_text(source.get("title") or previous.get("title"), 180)
    if not title:
        return None
    alert_id = _text(source.get("id") or previous.get("id"), 40) or uuid.uuid4().hex[:12]
    areas = []
    for item in list(source.get("areas") or previous.get("areas") or []):
        area_id = portal_ops._area_id(item)
        if area_id and area_id not in areas:
            areas.append(area_id)
    single = portal_ops._area_id(source.get("area") or previous.get("area"))
    if single and single not in areas:
        areas.append(single)
    clients = []
    for item in list(source.get("clients") or previous.get("clients") or []):
        slug = portal_clients.slugify(item)
        if slug and slug not in clients:
            clients.append(slug)
    severity = portal_ops_room.map_rating(source.get("severity") or source.get("rating") or previous.get("severity")) or "HIGH"
    if severity not in {"HIGH", "EXTREME", "MEDIUM", "LOW"}:
        severity = "HIGH"
    status_raw = _text(source.get("status") or previous.get("status") or "active", 20).lower()
    status = "resolved" if status_raw in {"resolved", "closed", "cleared"} else "active"
    created = _text(source.get("created_at") or previous.get("created_at"), 40) or portal_store.utc_now()
    updated = portal_store.utc_now()
    updates = []
    for item in list(previous.get("updates") or []) + list(source.get("updates") or []):
        if isinstance(item, str):
            text = portal_ops_room.sanitize_text(item, 400)
            stamp = updated
        elif isinstance(item, dict):
            text = portal_ops_room.sanitize_text(item.get("text") or item.get("detail") or item.get("update"), 400)
            stamp = _text(item.get("at") or item.get("when"), 40) or updated
        else:
            continue
        if text:
            updates.append({"at": stamp, "text": text})
    extra = portal_ops_room.sanitize_text(source.get("update"), 400)
    if extra:
        updates.append({"at": updated, "text": extra})
    # Keep a stable trail without duplicate consecutive lines.
    trail = []
    seen = set()
    for item in updates:
        marker = (item.get("at"), item.get("text"))
        if marker in seen:
            continue
        seen.add(marker)
        trail.append(item)
    resolved_at = _text(source.get("resolved_at") or previous.get("resolved_at"), 40)
    if status == "resolved" and not resolved_at:
        resolved_at = updated
    if status == "active":
        resolved_at = ""
    return {
        "id": alert_id,
        "title": title,
        "detail": portal_ops_room.sanitize_text(source.get("detail") or previous.get("detail"), 800),
        "area": areas[0] if areas else "",
        "areas": areas,
        "clients": clients,
        "severity": severity,
        "status": status,
        "created_at": created,
        "updated_at": updated,
        "resolved_at": resolved_at,
        "updates": trail[-20:],
    }


def merge_flash_alerts(current: list[Any] | None, incoming: object, *, replace: bool = False) -> list[dict[str, Any]]:
    stored = [] if replace else [item for item in (current or []) if isinstance(item, dict)]
    by_id = {str(item.get("id")): item for item in stored if item.get("id")}
    rows = incoming if isinstance(incoming, list) else ([incoming] if isinstance(incoming, dict) else [])
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        existing = by_id.get(str(raw.get("id") or ""))
        cleaned = clean_flash_alert(raw, existing=existing)
        if not cleaned:
            continue
        by_id[cleaned["id"]] = cleaned
    ordered = list(by_id.values())
    ordered.sort(key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)
    return ordered


def ingest_flash_alerts(payload: dict[str, Any], tenant: str = "emerald") -> list[dict[str, Any]]:
    slug = (tenant or payload.get("tenant") or "emerald").strip().lower() or "emerald"
    content = portal_ops_room.ensure_seeded(slug)
    incoming = payload.get("flash_alerts")
    if incoming is None:
        incoming = payload
    mode = _text(payload.get("mode"), 20).lower() or "merge"
    alerts = merge_flash_alerts(content.get("flash_alerts") or [], incoming, replace=mode == "replace")
    content["flash_alerts"] = alerts
    content["updated_at"] = portal_store.utc_now()
    portal_store.save_ops_room_content(slug, content)
    return alerts


def visible_flash_alerts(
    alerts: list[Any] | None,
    *,
    area_ids: list[str] | None = None,
    client_slug: str = "",
    include_resolved: bool = True,
) -> list[dict[str, Any]]:
    wanted = set(area_ids or [])
    client_key = portal_clients.slugify(client_slug)
    visible = []
    for item in alerts or []:
        if not isinstance(item, dict):
            continue
        if not include_resolved and item.get("status") == "resolved":
            continue
        areas = [area_id for area_id in (item.get("areas") or []) if area_id]
        clients = [portal_clients.slugify(slug) for slug in (item.get("clients") or [])]
        if client_key:
            if clients and client_key not in clients:
                continue
            if wanted and areas and not (wanted & set(areas)) and client_key not in clients:
                continue
        elif wanted and areas and not (wanted & set(areas)):
            continue
        visible.append(item)
    return visible


def viewer_scope(user: dict[str, Any] | None, tenant: str, requested_client: str = "") -> dict[str, Any]:
    actor = user or {}
    role = actor.get("role") or ""
    linked = ""
    if role == "viewer" and actor.get("id"):
        linked = portal_store.get_viewer_client(tenant, actor["id"])
    requested = portal_clients.slugify(requested_client)
    operator = role == "admin" or (role == "viewer" and not linked)
    client_slug = linked
    if operator and requested:
        client_slug = requested
    client = portal_clients.get_client(tenant, client_slug) if client_slug else None
    if client_slug and client is None:
        if operator:
            client_slug = ""
        else:
            raise HomeError("This account is linked to a client that is not in the directory.", 403)
    area_ids = []
    if client:
        for area in client.get("areas") or []:
            area_id = portal_clients.AREA_IDS.get(str(area).lower()) or portal_ops._area_id(area)
            if area_id and area_id not in area_ids:
                area_ids.append(area_id)
    return {
        "role": role,
        "user_id": str(actor.get("id") or ""),
        "operator": operator,
        "linked_client": linked,
        "client_slug": client["slug"] if client else "",
        "client": client,
        "area_ids": area_ids,
        "can_switch": operator,
        "home": "client" if client else "portfolio",
    }


def save_viewer_mapping(payload: dict[str, Any], tenant: str = "emerald") -> dict[str, Any]:
    slug = (tenant or payload.get("tenant") or "emerald").strip().lower() or "emerald"
    user_id = _text(payload.get("user_id"), 80)
    email = _text(payload.get("email"), 160).lower()
    user = portal_store.get_user(user_id) if user_id else None
    if user is None and email:
        user = portal_store.get_user_by_email(slug, email)
    if user is None:
        raise HomeError("Viewer account not found.", 404)
    if user.get("role") != "viewer":
        raise HomeError("Only viewer accounts can be linked to a client.")
    client_slug = portal_clients.slugify(payload.get("client_slug") or payload.get("client") or "")
    if client_slug and portal_clients.get_client(slug, client_slug) is None:
        raise HomeError("Client not found.", 404)
    stored = portal_store.save_viewer_client(slug, user["id"], client_slug)
    stored["email"] = user.get("email") or ""
    stored["display_name"] = user.get("display_name") or ""
    return stored


def list_viewer_mappings(tenant: str = "emerald") -> list[dict[str, Any]]:
    rows = []
    for item in portal_store.list_viewer_clients(tenant):
        user = portal_store.get_user(item["user_id"]) or {}
        rows.append(
            {
                "user_id": item["user_id"],
                "email": user.get("email") or "",
                "display_name": user.get("display_name") or "",
                "client_slug": item.get("client_slug") or "",
                "updated_at": item.get("updated_at") or "",
            }
        )
    return rows


def apply_scope(payload: dict[str, Any], scope: dict[str, Any], tenant: str) -> dict[str, Any]:
    scoped = dict(payload)
    scoped["viewer"] = {
        "role": scope.get("role") or "",
        "operator": bool(scope.get("operator")),
        "home": scope.get("home") or "portfolio",
        "can_switch": bool(scope.get("can_switch")),
        "client_slug": scope.get("client_slug") or "",
        "client": scope.get("client"),
        "area_ids": list(scope.get("area_ids") or []),
        "user_id": str((scope.get("user_id") or "")),
    }
    client = scope.get("client")
    area_ids = list(scope.get("area_ids") or [])
    documents = ((scoped.get("library") or {}).get("documents") or [])
    if client:
        documents = portal_clients.documents_for_client(tenant, client)
        scoped["library"] = {
            "documents": documents,
            "clients": portal_ops_room.client_sections(documents),
            "count": len(documents),
        }
        scoped["client_directory"] = {
            "ok": True,
            "clients": [client],
            "weekly_recipients": [],
        }
        scoped["proposals"] = [
            item
            for item in (scoped.get("proposals") or [])
            if portal_clients.slugify(item.get("client_slug") or item.get("client_name")) == client["slug"]
            or portal_clients.client_matches(item.get("client_name") or "", client)
        ]
        area_data = dict(scoped.get("area_data") or {})
        scoped["areas"] = [item for item in (scoped.get("areas") or []) if item.get("id") in area_ids]
        scoped["area_data"] = {area_id: area_data.get(area_id) or {} for area_id in area_ids}
        live = dict(scoped.get("live") or {})
        live["events"] = [
            item for item in (live.get("events") or []) if set(item.get("areas") or []) & set(area_ids)
        ]
        live["operational"] = [
            item for item in (live.get("operational") or []) if set(item.get("areas") or []) & set(area_ids)
        ]
        live["count"] = len(live["events"])
        scoped["live"] = live
        scoped["country_slots"] = portal_clients.report_slots(documents, client.get("areas") or [])
        scoped["featured_reports"] = featured_client_reports(client, documents)
        if scoped.get("picture"):
            picture = dict(scoped["picture"])
            picture["produced"] = [
                item
                for item in (picture.get("produced") or [])
                if not item.get("client")
                or item.get("client") == "General issue"
                or portal_clients.client_matches(item.get("client") or "", client)
            ]
            scoped["picture"] = picture
    alerts = visible_flash_alerts(
        scoped.get("flash_alerts") or [],
        area_ids=area_ids or None,
        client_slug=(client or {}).get("slug") or "",
    )
    scoped["flash_alerts"] = alerts
    scoped["executive"] = executive_summary(scoped.get("area_data") or {}, wanted=area_ids or None)
    scoped["area_data"] = attach_area_features(
        scoped.get("area_data") or {},
        live=scoped.get("live") or {},
        documents=documents,
        fallback_stamp=scoped.get("as_of") or "",
    )
    return scoped


def enrich_dashboard(payload: dict[str, Any], tenant: str) -> dict[str, Any]:
    room = portal_ops_room.room_payload(tenant, include_picture=False)
    snapshot = dict(payload.get("snapshot") or {})
    areas = dict(snapshot.get("areas") or {})
    room_areas = room.get("area_data") or {}
    for area_id in HOME_AREAS:
        current = dict(areas.get(area_id) or portal_ops._empty_area(area_id))
        extra = room_areas.get(area_id) if isinstance(room_areas.get(area_id), dict) else {}
        if extra.get("rating") and not current.get("rating"):
            current["rating"] = extra.get("rating")
        for key in (
            "rating_history",
            "journey",
            "sites",
            "daily_counts",
            "trend_days",
            "triggers",
            "updated_at",
            "starlink",
            "starlink_note",
        ):
            if extra.get(key) and not current.get(key):
                current[key] = extra.get(key)
        if extra.get("governorates"):
            current["governorates"] = extra.get("governorates")
        if area_id == "syria":
            if extra.get("ratings"):
                current["ratings"] = extra.get("ratings")
            if extra.get("places"):
                current["places"] = extra.get("places")
        if area_id in {"syria", "dez"} and "pins" in extra:
            current["governorate_pins"] = extra.get("pins") or []
        if extra.get("rating"):
            current["rating"] = portal_ops_room.map_rating(current.get("rating") or extra.get("rating"))
        areas[area_id] = current
    areas = portal_ratings.apply_areas(areas, tenant)
    documents = ((room.get("library") or {}).get("documents") or [])
    live = payload.get("live") or room.get("live") or {}
    areas = attach_area_features(
        areas,
        live=live,
        documents=documents,
        fallback_stamp=snapshot.get("as_of") or snapshot.get("updated_at") or room.get("as_of") or "",
    )
    snapshot["areas"] = areas
    payload = dict(payload)
    payload["snapshot"] = snapshot
    payload["executive"] = executive_summary(areas)
    payload["flash_alerts"] = room.get("flash_alerts") or []
    payload["area_data"] = areas
    payload["areas"] = [{"id": area_id, "name": name} for area_id, name in portal_ops.AREAS]
    return payload
