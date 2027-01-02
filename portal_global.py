"""Emerald GeoRisk global view: catalogue, snapshot fields, and dashboard payload.

The page stays behind the existing admin login. A feature flag keeps it off
client and subscriber surfaces until a later rollout. Missing ratings stay
"Not rated"; nothing is invented from defaults.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import portal_ops

UK = ZoneInfo("Europe/London")
FLAG_ENV = "EMERALD_GLOBAL_VIEW"
MOVEMENT_VALUES = (
    "Normal movement",
    "Controlled movement",
    "Essential movement only",
)
RATING_VALUES = ("LOW", "MEDIUM", "HIGH", "EXTREME")
ADVISORY_BODIES = {
    "us": "US",
    "usa": "US",
    "united states": "US",
    "state department": "US",
    "us state department": "US",
    "uk": "UK",
    "fcdo": "UK",
    "uk fcdo": "UK",
    "foreign office": "UK",
}
ALERT_KINDS = ("ministry", "military", "embassy", "other")
MAX_LIST = 80
MAX_TEXT = 600
MAX_LABEL = 160

REGIONS: tuple[tuple[str, str], ...] = (
    ("middle-east", "Middle East"),
    ("east-africa", "East Africa"),
    ("west-central-africa", "West and Central Africa"),
    ("europe-americas", "Europe and Americas"),
)

# Covered countries for the global view. ops_area is the existing desk id when
# one exists. Gaza and West Bank stay separate from Israel.
COUNTRIES: tuple[dict[str, str], ...] = (
    {"id": "syria", "name": "Syria", "region": "middle-east", "ops_area": "syria", "iso": "SY", "admin": "Syria"},
    {"id": "iraq", "name": "Iraq", "region": "middle-east", "ops_area": "iraq", "iso": "IQ", "admin": "Iraq"},
    {"id": "saudi", "name": "Saudi Arabia", "region": "middle-east", "ops_area": "saudi", "iso": "SA", "admin": "Saudi Arabia"},
    {"id": "iran", "name": "Iran", "region": "middle-east", "ops_area": "iran", "iso": "IR", "admin": "Iran"},
    {"id": "israel", "name": "Israel", "region": "middle-east", "ops_area": "israel", "iso": "IL", "admin": "Israel"},
    {"id": "lebanon", "name": "Lebanon", "region": "middle-east", "ops_area": "lebanon", "iso": "LB", "admin": "Lebanon"},
    {"id": "jordan", "name": "Jordan", "region": "middle-east", "ops_area": "", "iso": "JO", "admin": "Jordan"},
    {"id": "kuwait", "name": "Kuwait", "region": "middle-east", "ops_area": "", "iso": "KW", "admin": "Kuwait"},
    {"id": "bahrain", "name": "Bahrain", "region": "middle-east", "ops_area": "", "iso": "BH", "admin": "Bahrain"},
    {"id": "qatar", "name": "Qatar", "region": "middle-east", "ops_area": "", "iso": "QA", "admin": "Qatar"},
    {"id": "uae", "name": "UAE", "region": "middle-east", "ops_area": "", "iso": "AE", "admin": "United Arab Emirates"},
    {"id": "oman", "name": "Oman", "region": "middle-east", "ops_area": "", "iso": "OM", "admin": "Oman"},
    {"id": "yemen", "name": "Yemen", "region": "middle-east", "ops_area": "", "iso": "YE", "admin": "Yemen"},
    {"id": "gaza", "name": "Gaza", "region": "middle-east", "ops_area": "", "iso": "", "admin": "Gaza"},
    {"id": "westbank", "name": "West Bank", "region": "middle-east", "ops_area": "", "iso": "", "admin": "Palestine"},
    {"id": "egypt", "name": "Egypt", "region": "middle-east", "ops_area": "egypt", "iso": "EG", "admin": "Egypt"},
    {"id": "sudan", "name": "Sudan", "region": "east-africa", "ops_area": "sudan", "iso": "SD", "admin": "Sudan"},
    {"id": "kenya", "name": "Kenya", "region": "east-africa", "ops_area": "kenya", "iso": "KE", "admin": "Kenya"},
    {"id": "uganda", "name": "Uganda", "region": "east-africa", "ops_area": "uganda", "iso": "UG", "admin": "Uganda"},
    {"id": "ethiopia", "name": "Ethiopia", "region": "east-africa", "ops_area": "ethiopia", "iso": "ET", "admin": "Ethiopia"},
    {"id": "rwanda", "name": "Rwanda", "region": "east-africa", "ops_area": "rwanda", "iso": "RW", "admin": "Rwanda"},
    {"id": "madagascar", "name": "Madagascar", "region": "east-africa", "ops_area": "madagascar", "iso": "MG", "admin": "Madagascar"},
    {"id": "nigeria", "name": "Nigeria", "region": "west-central-africa", "ops_area": "nigeria", "iso": "NG", "admin": "Nigeria"},
    {"id": "cameroon", "name": "Cameroon", "region": "west-central-africa", "ops_area": "cameroon", "iso": "CM", "admin": "Cameroon"},
    {"id": "benin", "name": "Benin", "region": "west-central-africa", "ops_area": "benin", "iso": "BJ", "admin": "Benin"},
    {"id": "mali", "name": "Mali", "region": "west-central-africa", "ops_area": "mali", "iso": "ML", "admin": "Mali"},
    {"id": "senegal", "name": "Senegal", "region": "west-central-africa", "ops_area": "senegal", "iso": "SN", "admin": "Senegal"},
    {"id": "cotedivoire", "name": "Ivory Coast", "region": "west-central-africa", "ops_area": "cotedivoire", "iso": "CI", "admin": "Ivory Coast"},
    {"id": "ukraine", "name": "Ukraine", "region": "europe-americas", "ops_area": "ukraine", "iso": "UA", "admin": "Ukraine"},
    {"id": "cuba", "name": "Cuba", "region": "europe-americas", "ops_area": "cuba", "iso": "CU", "admin": "Cuba"},
)

COUNTRY_IDS = tuple(item["id"] for item in COUNTRIES)
COUNTRY_BY_ID = {item["id"]: item for item in COUNTRIES}
COUNTRY_ALIASES = {
    "syria": "syria",
    "iraq": "iraq",
    "saudi": "saudi",
    "saudi arabia": "saudi",
    "ksa": "saudi",
    "iran": "iran",
    "israel": "israel",
    "lebanon": "lebanon",
    "jordan": "jordan",
    "kuwait": "kuwait",
    "bahrain": "bahrain",
    "qatar": "qatar",
    "uae": "uae",
    "united arab emirates": "uae",
    "oman": "oman",
    "yemen": "yemen",
    "gaza": "gaza",
    "gaza strip": "gaza",
    "west bank": "westbank",
    "westbank": "westbank",
    "west-bank": "westbank",
    "palestine": "westbank",
    "egypt": "egypt",
    "sudan": "sudan",
    "kenya": "kenya",
    "uganda": "uganda",
    "ethiopia": "ethiopia",
    "rwanda": "rwanda",
    "madagascar": "madagascar",
    "nigeria": "nigeria",
    "cameroon": "cameroon",
    "benin": "benin",
    "mali": "mali",
    "senegal": "senegal",
    "ivory coast": "cotedivoire",
    "cotedivoire": "cotedivoire",
    "cote d'ivoire": "cotedivoire",
    "côte d'ivoire": "cotedivoire",
    "ukraine": "ukraine",
    "cuba": "cuba",
}

REGION_BOUNDS = {
    "world": [[-35, -20], [55, 60]],
    "middle-east": [[12, 32], [38, 60]],
    "east-africa": [[-26, 22], [23, 52]],
    "west-central-africa": [[4, -18], [26, 16]],
    "europe-americas": [[19, -86], [53, 41]],
}


class GlobalError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def enabled() -> bool:
    raw = (os.environ.get(FLAG_ENV) or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _text(value: object, limit: int = MAX_TEXT) -> str:
    return " ".join(str(value or "").split())[:limit]


def country_id(value: object) -> str | None:
    key = _text(value, 80).lower()
    return COUNTRY_ALIASES.get(key)


def empty_global() -> dict[str, Any]:
    return {
        "countries": {},
        "advisory_changes": [],
        "official_alerts": [],
        "source_health": [],
    }


def _canonical_rating(value: object) -> str:
    key = _text(value, 40).upper()
    if key in RATING_VALUES:
        return key
    if "EXTREME" in key or "CRITICAL" in key or "SEVERE" in key:
        return "EXTREME"
    if "HIGH" in key:
        return "HIGH"
    if "MEDIUM" in key or "MODERATE" in key or "ELEVATED" in key or "CAUTION" in key:
        return "MEDIUM"
    if key == "LOW" or key.startswith("LOW "):
        return "LOW"
    return ""


def _canonical_movement(value: object) -> str:
    text = _text(value, 80)
    lowered = text.lower()
    for item in MOVEMENT_VALUES:
        if lowered == item.lower():
            return item
    if "essential" in lowered:
        return "Essential movement only"
    if "control" in lowered:
        return "Controlled movement"
    if "normal" in lowered:
        return "Normal movement"
    return ""


def _optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        try:
            number = int(float(value))
        except (TypeError, ValueError):
            return None
    if number < 0:
        return None
    return number


def _stamp(value: object) -> str:
    moment = portal_ops.parse_stamp(value)
    if moment is None:
        return _text(value, 40)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def format_uk(value: object) -> str:
    moment = portal_ops.parse_stamp(value)
    if moment is None:
        return ""
    return moment.astimezone(UK).strftime("%d %b %Y, %H:%M UK")


def _uk_today() -> datetime:
    return datetime.now(UK).replace(hour=0, minute=0, second=0, microsecond=0)


def _is_uk_today(value: object) -> bool:
    moment = portal_ops.parse_stamp(value)
    if moment is None:
        return False
    local = moment.astimezone(UK)
    start = _uk_today()
    return start <= local < start + timedelta(days=1)


def _clean_country_row(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    rating = _canonical_rating(raw.get("rating"))
    movement = _canonical_movement(raw.get("movement") or raw.get("movement_advice"))
    row: dict[str, Any] = {
        "rating": rating,
        "rating_raised_at": _stamp(raw.get("rating_raised_at") or raw.get("raised_at")),
        "movement": movement,
        "movement_today": _text(raw.get("movement_today") or raw.get("today_movement"), MAX_LABEL),
        "trend": _text(raw.get("trend"), MAX_LABEL),
        "bottom_line": _text(raw.get("bottom_line") or raw.get("bottomLine"), 280),
        "brief_title": _text(raw.get("brief_title"), MAX_LABEL),
        "brief_path": _text(raw.get("brief_path") or raw.get("brief_url"), 400),
        "changed_today": bool(raw.get("changed_today")),
    }
    incidents = _optional_int(raw.get("incidents_today") if "incidents_today" in raw else raw.get("incidents"))
    killed = _optional_int(raw.get("killed"))
    injured = _optional_int(raw.get("injured"))
    if incidents is not None:
        row["incidents_today"] = incidents
    if killed is not None:
        row["killed"] = killed
    if injured is not None:
        row["injured"] = injured
    if not any(
        [
            row["rating"],
            row["movement"],
            row["movement_today"],
            row["trend"],
            row["bottom_line"],
            row["brief_title"],
            row["brief_path"],
            row["changed_today"],
            "incidents_today" in row,
            "killed" in row,
            "injured" in row,
            row["rating_raised_at"],
        ]
    ):
        return None
    return row


def _clean_advisory(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    body_key = _text(item.get("body") or item.get("source"), 80).lower()
    body = ADVISORY_BODIES.get(body_key, "")
    if not body:
        if "fcdo" in body_key or body_key.startswith("uk"):
            body = "UK"
        elif "state" in body_key or body_key.startswith("us"):
            body = "US"
    previous_level = _text(item.get("previous_level") or item.get("old_level") or item.get("from"), 40)
    new_level = _text(item.get("new_level") or item.get("level") or item.get("to"), 40)
    country = country_id(item.get("country") or item.get("country_id") or item.get("place")) or ""
    country_name = _text(item.get("country_name") or item.get("place"), MAX_LABEL)
    if country:
        country_name = COUNTRY_BY_ID[country]["name"]
    elif not country_name:
        country_name = _text(item.get("country"), MAX_LABEL)
    if not body or not new_level:
        return None
    return {
        "body": body,
        "country": country,
        "country_name": country_name,
        "previous_level": previous_level,
        "new_level": new_level,
        "at": _stamp(item.get("at") or item.get("when") or item.get("changed_at")),
        "note": _text(item.get("note") or item.get("detail")),
    }


def _clean_alert(item: object) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    title = _text(item.get("title") or item.get("statement"), MAX_LABEL)
    if not title:
        return None
    kind = _text(item.get("kind") or item.get("type"), 40).lower() or "other"
    if kind not in ALERT_KINDS:
        kind = "other"
    verified = item.get("verified")
    if verified is None:
        verified = str(item.get("status") or "").lower() not in {"unverified", "reported"}
    country = country_id(item.get("country") or item.get("country_id")) or ""
    return {
        "source": _text(item.get("source"), MAX_LABEL) or "Official source",
        "kind": kind,
        "title": title,
        "detail": _text(item.get("detail") or item.get("note")),
        "at": _stamp(item.get("at") or item.get("when") or item.get("published_at")),
        "verified": bool(verified),
        "country": country,
        "country_name": COUNTRY_BY_ID[country]["name"] if country else _text(item.get("country_name"), MAX_LABEL),
        "source_url": _text(item.get("source_url") or item.get("url"), 400),
    }


def _clean_source(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    source = _text(item.get("source") or item.get("name"), MAX_LABEL)
    if not source:
        return None
    return {
        "source": source,
        "last_checked": _stamp(item.get("last_checked") or item.get("checked_at") or item.get("at")),
        "state": _text(item.get("state") or item.get("status"), 40) or "checked",
        "detail": _text(item.get("detail")),
    }


def _clean_list(raw: object, cleaner, limit: int = MAX_LIST) -> list:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise GlobalError("Each global list field must be a JSON array.")
    rows = []
    for item in raw[:limit]:
        cleaned = cleaner(item)
        if cleaned:
            rows.append(cleaned)
    return rows


def clean_global(raw: object) -> dict[str, Any]:
    if raw is None:
        return empty_global()
    if not isinstance(raw, dict):
        raise GlobalError("'global' must be a JSON object.")
    countries_raw = raw.get("countries")
    countries: dict[str, Any] = {}
    if countries_raw is None:
        countries = {}
    elif not isinstance(countries_raw, dict):
        raise GlobalError("'global.countries' must be a JSON object keyed by country id.")
    else:
        for key, value in countries_raw.items():
            cid = country_id(key)
            if cid is None:
                raise GlobalError("Unknown global country. Use a covered country id such as jordan or gaza.")
            cleaned = _clean_country_row(value)
            if cleaned:
                countries[cid] = cleaned
    return {
        "countries": countries,
        "advisory_changes": _clean_list(raw.get("advisory_changes"), _clean_advisory),
        "official_alerts": _clean_list(raw.get("official_alerts"), _clean_alert),
        "source_health": _clean_list(raw.get("source_health"), _clean_source, 40),
    }


def merge_global(current: object, incoming: object, *, replace: bool) -> dict[str, Any]:
    base = empty_global() if replace else clean_global(current or {})
    if incoming is None:
        return base
    patch = incoming if isinstance(incoming, dict) else None
    if patch is None:
        raise GlobalError("'global' must be a JSON object.")
    cleaned = clean_global(patch)
    if "countries" in patch:
        if replace:
            base["countries"] = cleaned["countries"]
        else:
            merged = dict(base.get("countries") or {})
            merged.update(cleaned["countries"])
            base["countries"] = merged
    if "advisory_changes" in patch:
        base["advisory_changes"] = cleaned["advisory_changes"]
    if "official_alerts" in patch:
        base["official_alerts"] = cleaned["official_alerts"]
    if "source_health" in patch:
        base["source_health"] = cleaned["source_health"]
    return base


def _area_rating(areas: dict[str, Any], ops_area: str) -> str:
    if not ops_area:
        return ""
    area = areas.get(ops_area) if isinstance(areas.get(ops_area), dict) else {}
    return _canonical_rating(area.get("rating"))


def _area_raised_at(areas: dict[str, Any], ops_area: str) -> str:
    if not ops_area:
        return ""
    area = areas.get(ops_area) if isinstance(areas.get(ops_area), dict) else {}
    history = area.get("rating_history") if isinstance(area.get("rating_history"), list) else []
    latest = ""
    latest_stamp = None
    for item in history:
        if not isinstance(item, dict):
            continue
        stamp = portal_ops.parse_stamp(item.get("at"))
        if stamp is None:
            continue
        if latest_stamp is None or stamp > latest_stamp:
            latest_stamp = stamp
            latest = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
    return latest or _text(area.get("updated_at"), 40)


def _changed_today(row: dict[str, Any], raised_at: str) -> bool:
    if row.get("changed_today"):
        return True
    if _is_uk_today(raised_at):
        return True
    movement = _text(row.get("movement_today"), MAX_LABEL).lower()
    return bool(movement) and movement not in {"unchanged", "steady", "no change", "—", "-"}


def _brief_for_country(country: dict[str, str], documents: list[dict[str, Any]], stored: dict[str, Any]) -> dict[str, str]:
    title = stored.get("brief_title") or ""
    path = stored.get("brief_path") or ""
    if path:
        return {"title": title or "Latest brief", "path": path, "label": title or "Open latest brief"}
    ops_area = country.get("ops_area") or ""
    matches = []
    names = {country["name"].lower(), country["id"]}
    if country["id"] == "saudi":
        names.update({"saudi arabia", "ksa"})
    if country["id"] == "cotedivoire":
        names.update({"ivory coast", "côte d'ivoire", "cote d'ivoire"})
    if country["id"] == "westbank":
        names.update({"west bank", "palestine"})
    for item in documents:
        if not isinstance(item, dict):
            continue
        region = _text(item.get("region"), 80).lower()
        if ops_area:
            try:
                import portal_ops_home

                if portal_ops_home.document_matches_area(item, ops_area):
                    matches.append(item)
                    continue
            except Exception:
                pass
        if region in names:
            matches.append(item)
    matches.sort(key=lambda item: str(item.get("document_date") or item.get("created_at") or ""), reverse=True)
    daily = [item for item in matches if _text(item.get("doc_type"), 40).lower() == "daily"]
    chosen = (daily or matches or [None])[0]
    if not chosen:
        return {"title": "", "path": "", "label": "No brief on file"}
    doc_id = _text(chosen.get("id"), 80)
    return {
        "title": _text(chosen.get("title"), MAX_LABEL),
        "path": f"/admin/library/{doc_id}" if doc_id else "",
        "label": "Open latest brief",
    }


def _display_number(value: object) -> str:
    if value is None or value == "":
        return "—"
    return str(value)


def build_payload(
    snapshot: dict[str, Any] | None,
    *,
    documents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    stored_snapshot = snapshot if isinstance(snapshot, dict) else {}
    stored_global = stored_snapshot.get("global") if isinstance(stored_snapshot.get("global"), dict) else {}
    try:
        cleaned = clean_global(stored_global)
    except GlobalError:
        cleaned = empty_global()
    areas = stored_snapshot.get("areas") if isinstance(stored_snapshot.get("areas"), dict) else {}
    docs = [item for item in (documents or []) if isinstance(item, dict)]
    countries = []
    for meta in COUNTRIES:
        stored = cleaned["countries"].get(meta["id"]) or {}
        rating = stored.get("rating") or _area_rating(areas, meta.get("ops_area") or "")
        # Joint Mali desk ratings stay on Mali only when no separate Ivory Coast rating exists.
        if meta["id"] == "cotedivoire" and not stored.get("rating"):
            rating = _area_rating(areas, "cotedivoire")
        raised_at = stored.get("rating_raised_at") or _area_raised_at(areas, meta.get("ops_area") or "")
        brief = _brief_for_country(meta, docs, stored)
        movement_today = stored.get("movement_today") or ""
        if not movement_today and meta.get("ops_area"):
            area = areas.get(meta["ops_area"]) if isinstance(areas.get(meta["ops_area"]), dict) else {}
            change = area.get("change") if isinstance(area.get("change"), dict) else {}
            movement_today = _text(change.get("label"), MAX_LABEL)
        row = {
            "id": meta["id"],
            "name": meta["name"],
            "region": meta["region"],
            "ops_area": meta.get("ops_area") or "",
            "iso": meta.get("iso") or "",
            "admin": meta.get("admin") or meta["name"],
            "rating": rating,
            "rating_label": rating or "Not rated",
            "rating_raised_at": raised_at,
            "rating_raised_uk": format_uk(raised_at),
            "movement": stored.get("movement") or "",
            "movement_label": stored.get("movement") or "—",
            "movement_today": movement_today,
            "movement_today_label": movement_today or "—",
            "trend": stored.get("trend") or "",
            "trend_label": stored.get("trend") or "—",
            "incidents_today": stored.get("incidents_today"),
            "incidents_today_label": _display_number(stored.get("incidents_today")),
            "killed": stored.get("killed"),
            "killed_label": _display_number(stored.get("killed")),
            "injured": stored.get("injured"),
            "injured_label": _display_number(stored.get("injured")),
            "bottom_line": stored.get("bottom_line") or "",
            "bottom_line_label": stored.get("bottom_line") or "—",
            "brief_title": brief["title"],
            "brief_path": brief["path"],
            "brief_label": brief["label"],
            "changed_today": _changed_today(stored, raised_at),
            "href": ("/admin/ops#" + meta["ops_area"]) if meta.get("ops_area") else ("/admin/global#" + meta["id"]),
        }
        countries.append(row)

    def _with_uk(item: dict[str, Any], key: str = "at") -> dict[str, Any]:
        row = dict(item)
        row[key + "_uk"] = format_uk(item.get(key))
        return row

    advisories = [_with_uk(item) for item in cleaned["advisory_changes"]]
    advisories.sort(key=lambda item: item.get("at") or "", reverse=True)
    alerts = [_with_uk(item) for item in cleaned["official_alerts"]]
    alerts.sort(key=lambda item: item.get("at") or "", reverse=True)
    sources = []
    for item in cleaned["source_health"]:
        row = dict(item)
        row["last_checked_uk"] = format_uk(item.get("last_checked")) or "Not checked"
        sources.append(row)
    return {
        "enabled": enabled(),
        "brand": "Emerald GeoRisk",
        "regions": [{"id": region_id, "name": name} for region_id, name in REGIONS],
        "countries": countries,
        "advisory_changes": advisories,
        "official_alerts": alerts,
        "verified_alerts": [item for item in alerts if item.get("verified")],
        "unverified_alerts": [item for item in alerts if not item.get("verified")],
        "source_health": sources,
        "rating_colours": {
            "LOW": "#00B050",
            "MEDIUM": "#FFC000",
            "HIGH": "#FF0000",
            "EXTREME": "#000000",
        },
        "advisory_chip": {"background": "#4A5560", "colour": "#FFFFFF"},
        "note": "Official statements are shown as filed. Unverified items stay separate and are not treated as confirmed.",
    }


def attach_dashboard(payload: dict[str, Any], tenant: str = "emerald") -> dict[str, Any]:
    documents = []
    stored = None
    try:
        import portal_store

        stored = portal_store.get_ops_snapshot(tenant)
    except Exception:
        stored = None
    try:
        import portal_ops_room

        room = portal_ops_room.room_payload(tenant, include_picture=False)
        documents = ((room.get("library") or {}).get("documents") or [])
    except Exception:
        documents = []
    # Use the stored desk snapshot only. Room defaults must not invent a rating.
    snapshot = stored if isinstance(stored, dict) else (payload.get("snapshot") if isinstance(payload.get("snapshot"), dict) else {})
    payload = dict(payload)
    payload["global"] = build_payload(snapshot, documents=documents)
    payload["global_view_enabled"] = enabled()
    return payload
