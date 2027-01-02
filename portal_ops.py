"""Operations-centre snapshot ingest and dashboard payload.

Verified desk findings are produced outside this repository. An authenticated
caller posts a JSON snapshot; the portal stores it and the admin dashboard
reads it. Live OSINT events are attached separately and labelled unverified.
"""

from __future__ import annotations

import copy
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import portal_config
import portal_records
import portal_store

UK = ZoneInfo("Europe/London")
DAMASCUS = ZoneInfo("Asia/Damascus")

AREAS: tuple[tuple[str, str], ...] = (
    ("syria", "Syria"),
    ("dez", "Deir ez-Zor"),
    ("me", "Middle East"),
    ("iraq", "Iraq"),
    ("sudan", "Sudan"),
    ("mali", "Mali & Côte d'Ivoire"),
    ("saudi", "Saudi Arabia"),
    ("cuba", "Cuba"),
    ("lebanon", "Lebanon"),
    ("uganda", "Uganda"),
    ("kenya", "Kenya"),
    ("ethiopia", "Ethiopia"),
    ("cameroon", "Cameroon"),
    ("cotedivoire", "Ivory Coast"),
    ("senegal", "Senegal"),
    ("madagascar", "Madagascar"),
    ("egypt", "Egypt"),
    ("nigeria", "Nigeria"),
    ("benin", "Benin"),
    ("rwanda", "Rwanda"),
    ("ukraine", "Ukraine"),
    ("iran", "Iran"),
    ("israel", "Israel"),
    ("hormuz", "Strait of Hormuz"),
)
AREA_IDS = tuple(item[0] for item in AREAS)
AREA_NAMES = {item[0]: item[1] for item in AREAS}
AREA_ALIASES = {
    "syria": "syria",
    "dez": "dez",
    "deir ez-zor": "dez",
    "deir ezzor": "dez",
    "deir ez zor": "dez",
    "me": "me",
    "middle east": "me",
    "iraq": "iraq",
    "sudan": "sudan",
    "mali": "mali",
    "mali & côte d'ivoire": "mali",
    "mali and cote d'ivoire": "mali",
    "saudi": "saudi",
    "saudi arabia": "saudi",
    "cuba": "cuba",
    "lebanon": "lebanon",
    "uganda": "uganda",
    "ug": "uganda",
    "kenya": "kenya",
    "kenyan": "kenya",
    "ke": "kenya",
    "ethiopia": "ethiopia",
    "et": "ethiopia",
    "ethiopian": "ethiopia",
    "cameroon": "cameroon",
    "cm": "cameroon",
    "cameroonian": "cameroon",
    "cameroun": "cameroon",
    "cotedivoire": "cotedivoire",
    "ivory coast": "cotedivoire",
    "ci": "cotedivoire",
    "côte d'ivoire": "cotedivoire",
    "côte d’ivoire": "cotedivoire",
    "cote d'ivoire": "cotedivoire",
    "cote divoire": "cotedivoire",
    "ivorian": "cotedivoire",
    "senegal": "senegal",
    "sn": "senegal",
    "senegalese": "senegal",
    "sénégal": "senegal",
    "madagascar": "madagascar",
    "mg": "madagascar",
    "malagasy": "madagascar",
    "egypt": "egypt",
    "eg": "egypt",
    "egyptian": "egypt",
    "nigeria": "nigeria",
    "ng": "nigeria",
    "nigerian": "nigeria",
    "benin": "benin",
    "bj": "benin",
    "beninese": "benin",
    "bénin": "benin",
    "rwanda": "rwanda",
    "rw": "rwanda",
    "rwandan": "rwanda",
    "rwandese": "rwanda",
    "ukraine": "ukraine",
    "ukrainian": "ukraine",
    "ua": "ukraine",
    "ukr": "ukraine",
    "iran": "iran",
    "iranian": "iran",
    "ir": "iran",
    "irn": "iran",
    "israel": "israel",
    "israeli": "israel",
    "il": "israel",
    "isr": "israel",
    "hormuz": "hormuz",
    "strait of hormuz": "hormuz",
    "strait of hormuz / gulf": "hormuz",
    "persian gulf": "hormuz",
    "gulf of oman": "hormuz",
}

DEFAULT_AREA_RATINGS = {
    "uganda": "MEDIUM",
    "kenya": "HIGH",
    "ethiopia": "HIGH",
    "cameroon": "HIGH",
    "cotedivoire": "MEDIUM",
    "senegal": "LOW",
    "madagascar": "MEDIUM",
    "egypt": "MEDIUM",
    "nigeria": "HIGH",
    "benin": "MEDIUM",
    "rwanda": "LOW",
    "ukraine": "EXTREME",
    "iran": "HIGH",
    "israel": "HIGH",
}


def unknown_area_message() -> str:
    names = list(AREA_IDS)
    return "Unknown area. Use " + ", ".join(names[:-1]) + " or " + names[-1] + "."

AREA_SECTIONS = (
    "rating",
    "rating_note",
    "ratings",
    "headlines",
    "counts",
    "trend",
    "pins",
    "triggers",
    "air",
)
TOP_SECTIONS = (
    "as_of",
    "snapshot_label",
    "callout",
    "areas",
    "desks",
    "schedule",
    "platform",
    "global",
)

ME_COUNTRIES = {
    "lebanon",
    "israel",
    "palestine",
    "jordan",
    "iran",
    "yemen",
    "bahrain",
    "kuwait",
    "qatar",
    "uae",
    "united arab emirates",
    "oman",
    "maritime",
    "syria",
    "iraq",
    "saudi arabia",
    "saudi & yemen",
    "saudi and yemen",
    "levant",
    "gulf",
    "middle east",
    "red sea",
    "gulf of aden",
}
MALI_COUNTRIES = {"mali", "ivory coast", "côte d'ivoire", "cote d'ivoire", "cote divoire"}

DESK_STALE_AFTER = timedelta(hours=18)
LIVE_STALE_AFTER = timedelta(minutes=20)
MAX_LIST = 80
MAX_TEXT = 600
MAX_RATING_NOTE = 1000
MAX_LABEL = 160


class OpsError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _text(value: object, limit: int = MAX_TEXT) -> str:
    return " ".join(str(value or "").split())[:limit]


def _area_id(value: object) -> str | None:
    key = _text(value, 80).lower()
    return AREA_ALIASES.get(key)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def format_uk(moment: datetime | None) -> str:
    if moment is None:
        return ""
    return moment.astimezone(UK).strftime("%d %b %Y, %H:%M UK")


def format_damascus(moment: datetime | None) -> str:
    if moment is None:
        return ""
    return moment.astimezone(DAMASCUS).strftime("%d %b %Y, %H:%M Damascus")


def parse_stamp(value: object) -> datetime | None:
    text = _text(value, 40)
    if not text:
        return None
    raw = text.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def empty_snapshot() -> dict[str, Any]:
    return {
        "as_of": "",
        "snapshot_label": "",
        "callout": "",
        "areas": {area_id: _empty_area(area_id) for area_id in AREA_IDS},
        "desks": [],
        "schedule": [],
        "platform": {"note": "", "sites": []},
        "global": {
            "countries": {},
            "advisory_changes": [],
            "official_alerts": [],
            "source_health": [],
        },
        "updated_at": "",
        "updated_areas": [],
        "updated_sections": [],
    }


def _empty_area(area_id: str) -> dict[str, Any]:
    return {
        "id": area_id,
        "name": AREA_NAMES[area_id],
        "rating": "",
        "rating_note": "",
        "ratings": [],
        "headlines": [],
        "counts": [],
        "trend": [],
        "pins": [],
        "triggers": [],
        "air": [],
        "updated_at": "",
    }


def _clean_rating_row(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    place = _text(item.get("place"), MAX_LABEL)
    rating = _text(item.get("rating"), 40)
    if not place and not rating:
        return None
    return {
        "place": place,
        "rating": rating,
        "change": _text(item.get("change")),
        "source": _text(item.get("source"), MAX_LABEL),
    }


def _clean_headline(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    title = _text(item.get("title"), MAX_LABEL)
    if not title:
        return None
    return {
        "title": title,
        "detail": _text(item.get("detail")),
        "source": _text(item.get("source"), MAX_LABEL),
    }


def _clean_count(item: object) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    measure = _text(item.get("measure"), MAX_LABEL)
    value = _text(item.get("value"), MAX_LABEL)
    if not measure and not value:
        return None
    numeric = item.get("numeric")
    try:
        numeric_value = float(numeric) if numeric is not None and numeric != "" else None
    except (TypeError, ValueError):
        numeric_value = None
    row: dict[str, Any] = {
        "measure": measure,
        "value": value,
        "source": _text(item.get("source"), MAX_LABEL),
    }
    if numeric_value is not None:
        row["numeric"] = numeric_value
    return row


def _clean_trend(item: object) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    label = _text(item.get("label"), 40)
    try:
        value = float(item.get("value"))
    except (TypeError, ValueError):
        return None
    if not label:
        return None
    return {"label": label, "value": value}


def _clean_pin(item: object, area_id: str) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    try:
        lat = float(item.get("lat"))
        lng = float(item.get("lng"))
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    label = _text(item.get("label"), MAX_LABEL)
    if not label:
        return None
    pin_id = _text(item.get("id"), 40) or f"{area_id}-{label[:24]}"
    return {
        "id": pin_id,
        "lat": lat,
        "lng": lng,
        "label": label,
        "detail": _text(item.get("detail")),
        "kind": _text(item.get("kind"), 80),
        "rating": _text(item.get("rating"), 40),
        "area": area_id,
        "layer": "verified",
        "timestamp": _text(item.get("timestamp") or item.get("when") or item.get("date"), 40),
        "place": _text(item.get("place") or item.get("location"), MAX_LABEL),
        "governorate": _text(item.get("governorate"), 80),
        "summary": _text(item.get("summary") or item.get("detail")),
        "source_url": _text(item.get("source_url") or item.get("url"), 400),
        "source_name": _text(item.get("source_name") or item.get("source"), 120),
    }


def _clean_trigger(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    trigger = _text(item.get("trigger"))
    if not trigger:
        return None
    return {
        "place": _text(item.get("place"), MAX_LABEL),
        "trigger": trigger,
        "status": _text(item.get("status"), MAX_LABEL),
    }


def _clean_air(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    place = _text(item.get("place"), MAX_LABEL)
    if not place:
        return None
    return {
        "place": place,
        "status": _text(item.get("status"), 40),
        "detail": _text(item.get("detail")),
    }


def _clean_desk(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    desk = _text(item.get("desk"), MAX_LABEL)
    if not desk:
        return None
    return {
        "desk": desk,
        "produced": _text(item.get("produced"), MAX_LABEL),
        "outcome": _text(item.get("outcome"), 40),
        "detail": _text(item.get("detail")),
        "hold": _text(item.get("hold"), MAX_LABEL),
    }


def _clean_schedule(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    run = _text(item.get("run"), MAX_LABEL)
    if not run:
        return None
    return {
        "run": run,
        "when": _text(item.get("when"), MAX_LABEL),
        "today": _text(item.get("today")),
    }


def _clean_site(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    site = _text(item.get("site"), MAX_LABEL)
    if not site:
        return None
    return {
        "site": site,
        "state": _text(item.get("state"), 40),
        "last": _text(item.get("last"), MAX_LABEL),
        "detail": _text(item.get("detail")),
    }


def _clean_list(raw: object, cleaner, limit: int = MAX_LIST) -> list:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise OpsError("Each list field must be a JSON array.")
    rows = []
    for item in raw[:limit]:
        cleaned = cleaner(item)
        if cleaned:
            rows.append(cleaned)
    return rows


def _clean_area_patch(area_id: str, raw: object) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise OpsError(f"Area '{area_id}' must be a JSON object.")
    patch: dict[str, Any] = {}
    if "rating" in raw:
        patch["rating"] = _text(raw.get("rating"), 40)
    if "rating_note" in raw:
        patch["rating_note"] = _text(raw.get("rating_note"), MAX_RATING_NOTE)
    if "ratings" in raw:
        patch["ratings"] = _clean_list(raw.get("ratings"), _clean_rating_row)
    if "headlines" in raw:
        patch["headlines"] = _clean_list(raw.get("headlines"), _clean_headline)
    if "counts" in raw:
        patch["counts"] = _clean_list(raw.get("counts"), _clean_count)
    if "trend" in raw:
        patch["trend"] = _clean_list(raw.get("trend"), _clean_trend, 31)
    if "pins" in raw:
        patch["pins"] = _clean_list(raw.get("pins"), lambda item: _clean_pin(item, area_id))
    if "triggers" in raw:
        patch["triggers"] = _clean_list(raw.get("triggers"), _clean_trigger)
    if "air" in raw:
        patch["air"] = _clean_list(raw.get("air"), _clean_air)
    if not patch:
        raise OpsError(f"Area '{area_id}' did not include any recognised fields.")
    return patch


def _normalise_areas(raw: object) -> dict[str, dict[str, Any]]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise OpsError("'areas' must be a JSON object keyed by area id.")
    patches: dict[str, dict[str, Any]] = {}
    for key, value in raw.items():
        area_id = _area_id(key)
        if area_id is None:
            raise OpsError(
                unknown_area_message()
            )
        patches[area_id] = _clean_area_patch(area_id, value)
    return patches


def merge_snapshot(current: dict[str, Any] | None, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise OpsError("The ingest body must be a JSON object.")
    mode = _text(payload.get("mode"), 20).lower() or "merge"
    if mode not in {"merge", "replace"}:
        raise OpsError("mode must be 'merge' or 'replace'.")

    snapshot = empty_snapshot() if mode == "replace" or not current else _copy_snapshot(current)
    updated_sections: list[str] = []
    updated_areas: list[str] = []

    if "as_of" in payload:
        stamp = parse_stamp(payload.get("as_of"))
        snapshot["as_of"] = stamp.strftime("%Y-%m-%dT%H:%M:%SZ") if stamp else _text(payload.get("as_of"), 40)
        updated_sections.append("as_of")
    if "snapshot_label" in payload:
        snapshot["snapshot_label"] = _text(payload.get("snapshot_label"), MAX_LABEL)
        updated_sections.append("snapshot_label")
    if "callout" in payload:
        snapshot["callout"] = _text(payload.get("callout"), 800)
        updated_sections.append("callout")
    if "desks" in payload:
        snapshot["desks"] = _clean_list(payload.get("desks"), _clean_desk)
        updated_sections.append("desks")
    if "schedule" in payload:
        snapshot["schedule"] = _clean_list(payload.get("schedule"), _clean_schedule)
        updated_sections.append("schedule")
    if "platform" in payload:
        platform = payload.get("platform")
        if platform is None:
            snapshot["platform"] = {"note": "", "sites": []}
        elif not isinstance(platform, dict):
            raise OpsError("'platform' must be a JSON object.")
        else:
            snapshot["platform"] = {
                "note": _text(platform.get("note")),
                "sites": _clean_list(platform.get("sites"), _clean_site, 20),
            }
        updated_sections.append("platform")
    if "global" in payload:
        import portal_global

        try:
            snapshot["global"] = portal_global.merge_global(
                snapshot.get("global"),
                payload.get("global"),
                replace=mode == "replace",
            )
        except portal_global.GlobalError as exc:
            raise OpsError(str(exc), exc.status) from exc
        updated_sections.append("global")

    area_patches = _normalise_areas(payload.get("areas"))
    shorthand_area = _area_id(payload.get("area")) if payload.get("area") else None
    if payload.get("area") and shorthand_area is None:
        raise OpsError(unknown_area_message())
    if shorthand_area:
        shorthand = {key: payload[key] for key in AREA_SECTIONS if key in payload}
        if shorthand:
            area_patches[shorthand_area] = _clean_area_patch(shorthand_area, shorthand)

    now = portal_store.utc_now()
    for area_id, patch in area_patches.items():
        area = snapshot["areas"].setdefault(area_id, _empty_area(area_id))
        area.update(patch)
        area["id"] = area_id
        area["name"] = AREA_NAMES[area_id]
        area["updated_at"] = now
        updated_areas.append(area_id)
    if area_patches:
        updated_sections.append("areas")

    if not updated_sections:
        raise OpsError("The snapshot did not include any recognised fields to store.")

    snapshot["updated_at"] = now
    snapshot["updated_areas"] = updated_areas
    snapshot["updated_sections"] = updated_sections
    return snapshot


def _copy_snapshot(current: dict[str, Any]) -> dict[str, Any]:
    snapshot = empty_snapshot()
    snapshot["as_of"] = _text(current.get("as_of"), 40)
    snapshot["snapshot_label"] = _text(current.get("snapshot_label"), MAX_LABEL)
    snapshot["callout"] = _text(current.get("callout"), 800)
    snapshot["updated_at"] = _text(current.get("updated_at"), 40)
    desks = current.get("desks") if isinstance(current.get("desks"), list) else []
    schedule = current.get("schedule") if isinstance(current.get("schedule"), list) else []
    snapshot["desks"] = _clean_list(desks, _clean_desk)
    snapshot["schedule"] = _clean_list(schedule, _clean_schedule)
    platform = current.get("platform") if isinstance(current.get("platform"), dict) else {}
    snapshot["platform"] = {
        "note": _text(platform.get("note")),
        "sites": _clean_list(platform.get("sites") or [], _clean_site, 20),
    }
    import portal_global

    try:
        snapshot["global"] = portal_global.clean_global(current.get("global") or {})
    except portal_global.GlobalError:
        snapshot["global"] = portal_global.empty_global()
    areas = current.get("areas") if isinstance(current.get("areas"), dict) else {}
    for area_id in AREA_IDS:
        raw = areas.get(area_id) if isinstance(areas.get(area_id), dict) else {}
        area = _empty_area(area_id)
        if raw:
            try:
                area.update(_clean_area_patch(area_id, {key: raw[key] for key in AREA_SECTIONS if key in raw} or {"rating": raw.get("rating") or ""}))
            except OpsError:
                pass
            area["updated_at"] = _text(raw.get("updated_at"), 40)
        snapshot["areas"][area_id] = area
    return snapshot


def ingest_snapshot(payload: dict[str, Any], tenant: str = "emerald") -> dict[str, Any]:
    slug = (tenant or payload.get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(slug) is None:
        raise OpsError("Unknown tenant.")
    current = portal_store.get_ops_snapshot(slug)
    snapshot = merge_snapshot(current, payload)
    portal_store.save_ops_snapshot(slug, snapshot)
    return snapshot


def snapshot_has_desk_data(snapshot: dict[str, Any] | None) -> bool:
    if not snapshot:
        return False
    if snapshot.get("desks") or snapshot.get("schedule") or snapshot.get("callout"):
        return True
    platform = snapshot.get("platform") or {}
    if platform.get("sites") or platform.get("note"):
        return True
    areas = snapshot.get("areas") or {}
    for area in areas.values():
        if not isinstance(area, dict):
            continue
        if area.get("rating") or area.get("ratings") or area.get("headlines") or area.get("counts"):
            return True
        if area.get("pins") or area.get("triggers") or area.get("air") or area.get("trend"):
            return True
    global_block = snapshot.get("global") if isinstance(snapshot.get("global"), dict) else {}
    if global_block.get("countries") or global_block.get("advisory_changes") or global_block.get("official_alerts") or global_block.get("source_health"):
        return True
    return False


def _country_key(value: object) -> str:
    return _text(value, 80).lower()


NON_SECURITY_LIVE_RE = re.compile(
    r"\b("
    r"notam|airport status|airspace status|airport closed|airspace closed|"
    r"travel advisory|travel advice|embassy notice|embassy alert|embassy advisory|"
    r"evacuation flight|evacuation notice|evacuation order|weather|hurricane|cyclone|typhoon|storm warning|earthquake|seismic|"
    r"chemical fire|factory fire|flights cancelled|flights canceled|airport road|"
    r"extreme heat|heatwave|heat wave|cold snap|freezing|heavy rain|rainfall|fog|visibility|"
    r"flood\w*|wildfire|bushfire|landslide|mudslide|volcan\w*|eruption|tsunami|"
    r"power outage|power cut|blackout|water outage|water cut|water shortage|"
    r"building collapse|facade collapse|collapsed building|"
    r"sentenc\w*|court ruling|funeral|election|diplomatic statement"
    r")\b",
    re.I,
)
SECURITY_LIVE_RE = re.compile(
    r"\b("
    r"strike|airstrike|air strike|clash|armed attack|attack|shooting|intercept\w*|"
    r"killed|killing|murder|violent crime|arrest\w*|raid\w*|maritime attack|"
    r"protest\w*|unrest|riot\w*|deployment|deployed|troops"
    r")\b",
    re.I,
)
NON_SECURITY_CATEGORIES = {
    "seismic",
    "weather",
    "earthquake",
    "disaster",
    "natural disaster",
    "advisory",
    "travel",
    "infrastructure",
    "politics",
}
SECURITY_CATEGORIES = {
    "conflict",
    "security",
    "protest",
    "crime",
    "military",
    "unrest",
    "attack",
}


OPERATIONAL_SECTIONS = (
    ("aviation", "Aviation & Airspace"),
    ("travel", "Travel Advisories"),
    ("protests", "Protests & Civil Unrest"),
    ("borders", "Land Border Crossings"),
    ("maritime", "Maritime"),
    ("utilities", "Utilities & Infrastructure"),
    ("weather", "Weather"),
    ("disasters", "Natural Disasters"),
    ("health", "Health & Medical"),
)
OPERATIONAL_PATTERNS = (
    ("aviation", re.compile(r"\b(notam|airport|airspace|flight ban|flight|flights cancelled|flights canceled|airport road|aviation)\b", re.I)),
    ("travel", re.compile(r"\b(travel advisory|travel advice|embassy|consular|evacuation flight|evacuation notice|evacuation order|fcdo)\b", re.I)),
    ("protests", re.compile(r"\b(protest\w*|demonstration|sit-in|roadblock|unrest|riot\w*)\b", re.I)),
    ("maritime", re.compile(r"\b(maritime|shipping|strait of hormuz|persian gulf|gulf of oman|red sea|port restriction|vessel|tanker)\b", re.I)),
    ("borders", re.compile(r"\b(border crossing|land border|border post|border)\b", re.I)),
    ("utilities", re.compile(r"\b(power outage|power cut|blackout|water outage|water cut|water shortage|fuel|telecom\w*|building collapse|facade collapse|chemical fire|factory fire)\b", re.I)),
    (
        "disasters",
        re.compile(
            r"\b("
            r"earthquake|seismic|aftershock|flood\w*|wildfire|bushfire|landslide|mudslide|"
            r"volcan\w*|eruption|tsunami|"
            r"(?:hurricane|cyclone|typhoon|storm).{0,48}(?:struck|hit|landfall|made landfall|recovery)|"
            r"(?:struck|hit|landfall|recovery).{0,48}(?:hurricane|cyclone|typhoon|storm)"
            r")\b",
            re.I,
        ),
    ),
    ("weather", re.compile(r"\b(weather|forecast|severe weather|storm warning|rain warning|heat warning|cold front|gale warning|hurricane warning|cyclone warning|extreme heat|heatwave|heat wave|cold snap|freezing|heavy rain|rainfall|rain|fog|visibility|cooler weather)\b", re.I)),
    ("health", re.compile(r"\b(disease|outbreak|hospital|medical|dengue|cholera)\b", re.I)),
)
WEATHER_CONDITIONS = (
    ("heat", "Heat"),
    ("cold", "Cold"),
    ("rain", "Rain"),
    ("fog", "Fog/visibility"),
)
WEATHER_CONDITION_PATTERNS = (
    ("heat", re.compile(r"\b(extreme heat|heatwave|heat wave|heat warning|high temperature)\b", re.I)),
    ("cold", re.compile(r"\b(cold front|cold snap|freezing|cooler weather|extreme cold|cold warning)\b", re.I)),
    ("rain", re.compile(r"\b(rain|rainfall|heavy rain|rain warning|shower)\b", re.I)),
    ("fog", re.compile(r"\b(fog|visibility|mist|reduced visibility)\b", re.I)),
)


def operational_category(event: dict[str, Any] | None) -> str:
    if not isinstance(event, dict):
        return ""
    category = _text(event.get("category") or event.get("feed_category"), 80).lower()
    text = " ".join(
        _text(event.get(key), 280)
        for key in ("title", "summary", "category", "feed_category", "place", "location_name")
    )
    if category in {"seismic", "earthquake", "disaster", "natural disaster"}:
        return "disasters"
    for key, pattern in OPERATIONAL_PATTERNS:
        if pattern.search(text):
            return key
    if category == "weather":
        return "weather"
    return ""


def weather_conditions_for(event: dict[str, Any] | None) -> list[str]:
    if not isinstance(event, dict):
        return []
    found: list[str] = []
    explicit = _text(event.get("condition"), 40).lower()
    if explicit in {key for key, _label in WEATHER_CONDITIONS}:
        found.append(explicit)
    raw_conditions = event.get("conditions")
    if isinstance(raw_conditions, list):
        for item in raw_conditions:
            key = _text(item, 40).lower()
            if key in {name for name, _label in WEATHER_CONDITIONS} and key not in found:
                found.append(key)
    text = " ".join(
        _text(event.get(key), 280)
        for key in ("title", "summary", "category", "feed_category", "place", "location_name")
    )
    for key, pattern in WEATHER_CONDITION_PATTERNS:
        if pattern.search(text) and key not in found:
            found.append(key)
    return found


def weather_condition(event: dict[str, Any] | None) -> str:
    found = weather_conditions_for(event)
    return found[0] if found else ""


def is_security_live_event(event: dict[str, Any] | None) -> bool:
    """Keep genuine security incidents and drop non-security live-map items."""
    if not isinstance(event, dict):
        return False
    category = _text(event.get("category") or event.get("feed_category"), 80).lower()
    text = " ".join(
        _text(event.get(key), 280)
        for key in ("title", "summary", "category", "feed_category", "place", "location_name")
    )
    if category in NON_SECURITY_CATEGORIES or NON_SECURITY_LIVE_RE.search(text):
        return False
    section = operational_category(event)
    if section and section != "protests":
        return False
    if category in SECURITY_CATEGORIES or SECURITY_LIVE_RE.search(text):
        return True
    return False


GEOGRAPHY_PLACES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("dez", (
        "deir ez-zor", "deir ezzor", "deir ez zor", "deirez-zor", "دير الزور",
        "al-mayadin", "al mayadin", "mayadin", "الميادين",
        "subaykhan", "al-subaykhan", "al subaykhan",
        "al-bukamal", "al bukamal", "bukamal", "abu kamal", "albukamal", "البوكمال",
    )),
    ("syria", (
        "syria", "syrian", "damascus", "aleppo", "homs", "hama", "latakia", "lattakia",
        "tartus", "tartous", "idlib", "raqqa", "raqqa", "quneitra", "daraa", "dara'a",
        "suwayda", "sweida", "hasakah", "hasaka", "qamishli", "palmyra", "tadmur",
    )),
    ("iraq", (
        "iraq", "iraqi", "baghdad", "basra", "basrah", "erbil", "irbil", "mosul",
        "kirkuk", "najaf", "karbala", "sulaymaniyah", "sulaimaniya", "fallujah",
        "ramadi", "nasiriyah", "nineveh",
    )),
    ("sudan", (
        "sudan", "khartoum", "omdurman", "darfur", "port sudan", "kassala",
    )),
    ("mali", (
        "mali", "bamako", "cote d'ivoire", "côte d'ivoire", "cote divoire",
        "ivory coast", "abidjan", "yamoussoukro",
    )),
    ("saudi", (
        "saudi", "saudi arabia", "riyadh", "jeddah", "jiddah", "mecca", "makkah",
        "medina", "madinah", "dammam",
    )),
    ("cuba", (
        "cuba", "cuban", "havana", "la habana", "santiago de cuba", "holguin", "camaguey",
    )),
    ("lebanon", (
        "lebanon", "lebanese", "beirut", "sidon", "saida", "tyre", "sour",
    )),
    ("uganda", (
        "uganda", "ugandan", "kampala", "entebbe", "jinja", "gulu", "mbarara",
    )),
    ("kenya", (
        "kenya", "kenyan", "nairobi", "mombasa", "kisumu", "nakuru", "eldoret",
        "mandera", "wajir", "garissa", "dadaab", "lamu", "moyale", "marsabit",
        "isiolo", "turkana", "lodwar", "kakuma", "west pokot", "baringo",
        "samburu", "laikipia", "bungoma", "machakos", "elwak", "liboi",
        "hulugho", "north rift", "boni",
    )),
    ("ethiopia", (
        "ethiopia", "ethiopian", "addis ababa", "tigray", "mekelle", "amhara", "oromia", "bahir dar", "gondar", "metema",
    )),
    ("cameroon", (
        "cameroon", "cameroonian", "cameroun", "yaoundé", "yaounde", "douala", "bamenda", "buea", "maroua", "garoua", "limbé",
    )),
    ("cotedivoire", (
        "ivory coast", "côte d'ivoire", "côte d’ivoire", "cote d'ivoire", "cote d’ivoire", "cote divoire", "ivorian", "abidjan", "yamoussoukro", "bouaké", "bouake", "korhogo", "ferkessédougou",
    )),
    ("senegal", (
        "senegal", "senegalese", "sénégal", "dakar", "thiès", "thies", "ziguinchor", "casamance", "saint-louis senegal", "kaolack",
    )),
    ("madagascar", (
        "madagascar", "malagasy", "antananarivo", "toamasina", "mahajanga", "antsirabe", "toliara", "taolagnaro",
    )),
    ("egypt", (
        "egypt", "egyptian", "cairo", "alexandria", "giza", "luxor", "aswan", "north sinai", "south sinai", "sinai", "sharm el-sheikh", "hurghada", "suez",
    )),
    ("nigeria", (
        "nigeria", "nigerian", "lagos", "abuja", "kano", "maiduguri", "borno", "zamfara", "katsina", "kaduna", "sokoto", "benin city", "port harcourt", "ibadan",
    )),
    ("benin", (
        "benin", "beninese", "bénin", "cotonou", "parakou", "kandi", "porto-novo", "natitingou", "alibori",
    )),
    ("rwanda", (
        "rwanda", "rwandan", "rwandese", "kigali", "rubavu", "gisenyi", "rusizi", "ruhengeri", "musanze", "huye", "nyaruguru",
    )),
    ("ukraine", (
        "ukraine", "ukrainian", "kyiv", "kiev", "kharkiv", "odesa", "odessa", "lviv", "dnipro", "zaporizhzhia", "kherson", "donetsk", "luhansk", "sumy", "mykolaiv", "chernihiv", "crimea", "pokrovsk", "kramatorsk", "sloviansk",
    )),
    ("iran", (
        "iran", "iranian", "tehran", "isfahan", "shiraz", "mashhad", "tabriz", "qom", "ahvaz", "kermanshah", "bandar abbas", "bushehr",
    )),
    ("israel", (
        "israel", "israeli", "jerusalem", "tel aviv", "haifa", "beersheba", "eilat", "west bank", "gaza", "gaza strip", "golan", "golan heights", "ramallah", "bethlehem", "hebron", "nablus", "jenin",
    )),
    ("hormuz", (
        "hormuz", "strait of hormuz", "persian gulf", "arabian gulf", "gulf of oman",
    )),
    ("me", (
        "middle east", "israel", "israeli", "gaza", "palestine", "palestinian",
        "jordan", "amman", "iran", "tehran", "yemen", "sanaa", "bahrain", "kuwait",
        "qatar", "doha", "uae", "dubai", "abu dhabi", "oman", "muscat", "red sea",
        "levant", "gulf of aden",
    )),
)
SOMALIA_TOKENS = ("somalia", "somali", "mogadishu", "hargeisa", "puntland", "kismayo")
PRIMARY_AREA_ORDER = ("dez", "cuba", "lebanon", "uganda", "kenya", "iraq", "sudan", "mali", "saudi", "syria", "hormuz", "ethiopia", "cameroon", "cotedivoire", "senegal", "madagascar", "egypt", "nigeria", "benin", "rwanda", "ukraine", "iran", "israel", "me")
LIVE_CACHE_TTL = 15.0
_LIVE_LOCK = threading.Lock()
_LIVE_CACHE: dict[str, Any] = {"at": 0.0, "limit": 0, "payload": None}
_LAST_GOOD_LIVE: dict[str, Any] | None = None
_STORED_LIVE_CACHE: dict[str, Any] = {"key": "", "payload": None}


_PHRASE_PATTERNS: dict[str, re.Pattern[str]] = {}


def _phrase_pattern(token: str) -> re.Pattern[str]:
    compiled = _PHRASE_PATTERNS.get(token)
    if compiled is None:
        compiled = re.compile(r"(?<![a-z0-9])" + re.escape(token) + r"(?![a-z0-9])")
        _PHRASE_PATTERNS[token] = compiled
    return compiled


def _has_phrase(haystack: str, phrase: str) -> bool:
    token = (phrase or "").strip().lower()
    if not token or not haystack:
        return False
    if any(ord(char) > 127 for char in token) or " " in token or "-" in token or "'" in token:
        return token in haystack
    return _phrase_pattern(token).search(haystack) is not None


def _field_haystack(event: dict[str, Any], keys: tuple[str, ...]) -> str:
    parts = [_text(event.get(key), 400).lower() for key in keys]
    return " ".join(part for part in parts if part)


def _geography_haystack(event: dict[str, Any]) -> str:
    return _field_haystack(
        event,
        ("title", "summary", "location_name", "place", "governorate", "original_text"),
    )


def _match_geography(haystack: str) -> list[str]:
    title = haystack
    if "south sudan" in haystack:
        return []
    areas: list[str] = []
    somalia = any(_has_phrase(haystack, token) for token in SOMALIA_TOKENS)
    places = dict(GEOGRAPHY_PLACES)
    for area_id, phrases in GEOGRAPHY_PLACES:
        if area_id == "mali" and somalia and not any(_has_phrase(haystack, token) for token in ("mali", "bamako", "ivoire", "abidjan")):
            continue
        if any(_has_phrase(haystack, phrase) for phrase in phrases):
            areas.append(area_id)
    # Avoid confusing Nigeria's Benin City, Niger River and Niger Delta with neighbouring countries.
    if "benin" in areas:
        reduced = haystack
        for token in ("benin city", "bight of benin"):
            reduced = reduced.replace(token, " ")
        if not any(_has_phrase(reduced, phrase) for phrase in places["benin"]):
            areas = [a for a in areas if a != "benin"]
            if "benin city" in haystack and "nigeria" not in areas:
                areas.append("nigeria")
    if "cotedivoire" in areas and "mali" in areas:
        # Each Ivorian live item appears on one page only. Cross-border items that
        # also name Mali remain on the existing joint Mali and Côte d'Ivoire page.
        cross_border = any(_has_phrase(haystack, token) for token in ("mali", "malian", "bamako", "sikasso", "zegoua", "zégoua"))
        drop = "cotedivoire" if cross_border else "mali"
        areas = [a for a in areas if a != drop]
    if "kenya" in areas:
        kenya_named = _has_phrase(haystack, "kenya") or _has_phrase(haystack, "kenyan")
        neighbour = any(_has_phrase(haystack, token) for token in ("somalia", "somali", "ethiopia", "ethiopian", "uganda", "ugandan"))
        inland = any(_has_phrase(haystack, phrase) for phrase in (
            "nairobi", "mombasa", "kisumu", "nakuru", "eldoret", "garissa", "wajir",
            "lamu", "isiolo", "nakuru", "machakos", "bungoma", "kakuma", "lodwar",
        ))
        if neighbour and not kenya_named and not inland:
            areas = [area_id for area_id in areas if area_id != "kenya"]
    if "dez" in areas:
        areas.extend(["syria", "me"])
    if any(area_id in areas for area_id in ("syria", "iraq", "saudi", "lebanon", "hormuz")):
        areas.append("me")
    if "cuba" in areas:
        syria_named = any(_has_phrase(haystack, phrase) for phrase in places["syria"] + places["dez"])
        if not syria_named:
            areas = [area_id for area_id in areas if area_id not in {"syria", "dez"}]
    return _unique_areas(areas)


def _unique_areas(areas: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered = []
    for area_id in areas:
        if area_id and area_id not in seen:
            seen.add(area_id)
            ordered.append(area_id)
    return ordered


def geography_areas(event: dict[str, Any] | None) -> list[str]:
    """Classify from headline and body geography, ignoring the source outlet country."""
    item = event if isinstance(event, dict) else {}
    title = _text(item.get("title"), 240).lower()
    headline = _field_haystack(item, ("title", "summary", "original_text"))
    located = _field_haystack(item, ("location_name", "place", "governorate"))
    if "south sudan" in headline or "south sudan" in located or title.startswith("south sudan"):
        return []
    headline_areas = _match_geography(headline) if headline else []
    if headline_areas:
        return headline_areas
    if headline and located:
        return _match_geography((headline + " " + located).strip())
    return _match_geography(located) if located else []


def _country_fallback_areas(event: dict[str, Any]) -> list[str]:
    country = _country_key(event.get("country") or event.get("region"))
    governorate = _text(event.get("governorate"), 80)
    title = _text(event.get("title"), 240).lower()
    haystack = _geography_haystack(event)
    if country in {"south sudan", "ssd"} or title.startswith("south sudan") or "south sudan" in haystack:
        return []
    if any(_has_phrase(haystack, token) for token in SOMALIA_TOKENS) and country in MALI_COUNTRIES:
        return []
    areas: list[str] = []
    dez = governorate == "Deir ez-Zor" or _has_phrase(haystack, "deir ez-zor") or _has_phrase(haystack, "deir ezzor")
    if dez:
        areas.extend(["dez", "syria", "me"])
    elif country == "syria" or (governorate and country in {"", "syria"}):
        areas.extend(["syria", "me"])
    if country == "iraq":
        areas.extend(["iraq", "me"])
    if country == "sudan":
        areas.append("sudan")
    if country in {"saudi arabia", "saudi", "saudi & yemen", "saudi and yemen"}:
        areas.extend(["saudi", "me"])
    if country in MALI_COUNTRIES:
        if country == "mali":
            areas.append("mali")
        elif any(_has_phrase(haystack, token) for token in ("mali", "malian", "bamako", "sikasso")):
            areas.append("mali")
        else:
            areas.append("cotedivoire")
    if country == "cuba":
        areas.append("cuba")
    if country == "lebanon":
        areas.extend(["lebanon", "me"])
    if country in {"uganda", "ug"}:
        areas.append("uganda")
    if country in {"kenya", "ke", "kenyan"}:
        areas.append("kenya")
    if country in {'et', 'ethiopia', 'eth', 'ethiopian'}:
        areas.append("ethiopia")
    if country in {'cmr', 'cameroun', 'cameroonian', 'cm', 'cameroon'}:
        areas.append("cameroon")
    if country in {'sénégal', 'senegal', 'sn', 'senegalese', 'sen'}:
        areas.append("senegal")
    if country in {'mdg', 'mg', 'madagascar', 'malagasy'}:
        areas.append("madagascar")
    if country in {'egy', 'egyptian', 'egypt', 'eg'}:
        areas.append("egypt")
    if country in {'nigerian', 'ng', 'nga', 'nigeria'}:
        areas.append("nigeria")
    if country in {'benin', 'bj', 'bénin', 'beninese', 'ben'}:
        areas.append("benin")
    if country in {'rwa', 'rwandese', 'rw', 'rwandan', 'rwanda'}:
        areas.append("rwanda")
    if country in {"ukraine", "ukrainian", "ua", "ukr"}:
        areas.append("ukraine")
    if country in {"iran", "iranian", "ir", "irn"}:
        areas.append("iran")
    if country in {"israel", "israeli", "il", "isr", "palestine", "palestinian", "west bank", "gaza"}:
        areas.append("israel")
    if country in ME_COUNTRIES and "me" not in areas:
        areas.append("me")
    return _unique_areas(areas)


OTHER_COUNTRY_TOKENS = (
    "democratic republic of the congo",
    "dr congo",
    "drc",
    "ghana",
    "south africa",
    "somalia",
    "south sudan",
    "chad",
    "burkina faso",
    "guinea",
    "liberia",
    "sierra leone",
    "tanzania",
    "burundi",
    "mozambique",
    "zimbabwe",
    "zambia",
    "malawi",
    "angola",
    "botswana",
    "namibia",
    "gabon",
    "togo",
    "mauritania",
    "algeria",
    "morocco",
    "tunisia",
    "libya",
    "eritrea",
    "djibouti",
)


def _title_areas(event: dict[str, Any]) -> list[str]:
    title = _text(event.get("title"), 240).lower()
    if not title or title.startswith("south sudan") or "south sudan" in title:
        return []
    return _match_geography(title)


REGIONAL_TICKER_AREAS = {"me", "hormuz", "dez"}


def _named_other_country(haystack: str, area_id: str) -> bool:
    if area_id in REGIONAL_TICKER_AREAS:
        return False
    own = {area_id, AREA_NAMES.get(area_id, "").lower()}
    for area, name in AREAS:
        if area == area_id or area in REGIONAL_TICKER_AREAS:
            continue
        if _has_phrase(haystack, name.lower()):
            return True
    return any(_has_phrase(haystack, token) and token not in own for token in OTHER_COUNTRY_TOKENS)


def live_ticker_areas(event: dict[str, Any] | None) -> list[str]:
    """Areas whose country tickers may show this live item.

    The title decides when it names a country. A feed default country, or a
    dateline in the summary, does not put the item on another country's ticker.
    """
    item = event if isinstance(event, dict) else {}
    title_areas = _title_areas(item)
    place = _field_haystack(item, ("location_name", "place", "governorate"))
    place_areas = _match_geography(place) if place else []
    subject = _field_haystack(item, ("summary", "location_name", "place", "governorate", "original_text"))
    haystack = " ".join(part for part in (_text(item.get("title"), 240).lower(), subject) if part)
    if title_areas:
        areas = list(title_areas)
        # A place can keep a regional ticker, but a dateline must not add a different country
        # when the title already names the country the item is about.
        for area_id in place_areas:
            if area_id not in areas and not _named_other_country(_text(item.get("title"), 240).lower(), area_id):
                areas.append(area_id)
        return _unique_areas(areas)
    subject_areas = _match_geography(subject) if subject else []
    if not subject_areas:
        subject_areas = _country_fallback_areas(item)
    return [area_id for area_id in subject_areas if not _named_other_country(haystack, area_id)]


def live_item_belongs_on_ticker(event: dict[str, Any] | None, area_id: str) -> bool:
    return bool(area_id) and area_id in live_ticker_areas(event)


def classify_live_event(event: dict[str, Any]) -> list[str]:
    item = event if isinstance(event, dict) else {}
    geo = geography_areas(item)
    if geo:
        haystack = _geography_haystack(item)
        if any(token in haystack for token in ("hormuz", "persian gulf", "arabian gulf", "gulf of oman", "strait of hormuz")):
            if "hormuz" not in geo:
                geo.append("hormuz")
            if "me" not in geo:
                geo.append("me")
        return _unique_areas(geo)
    return _country_fallback_areas(item)


def primary_area_id(areas: list[str] | None) -> str:
    ids = list(areas or [])
    for area_id in PRIMARY_AREA_ORDER:
        if area_id in ids:
            return area_id
    return ids[0] if ids else ""


def area_display_name(area_id: str) -> str:
    return AREA_NAMES.get(area_id, area_id)


def live_payload_populated(payload: dict[str, Any] | None) -> bool:
    item = payload if isinstance(payload, dict) else {}
    return bool(item.get("events") or item.get("operational"))


def clear_live_cache() -> None:
    global _LAST_GOOD_LIVE
    with _LIVE_LOCK:
        _LIVE_CACHE["at"] = 0.0
        _LIVE_CACHE["limit"] = 0
        _LIVE_CACHE["payload"] = None
        _STORED_LIVE_CACHE["key"] = ""
        _STORED_LIVE_CACHE["payload"] = None
        _LAST_GOOD_LIVE = None


def _live_map_stamp(payload: dict[str, Any] | None) -> str:
    source = payload if isinstance(payload, dict) else {}
    summaries = source.get("summaries") if isinstance(source.get("summaries"), dict) else {}
    summary = source.get("summary") if isinstance(source.get("summary"), dict) else {}
    for value in (
        source.get("last_polled_at"),
        source.get("last_checked_at"),
        source.get("generated_at"),
        source.get("updated_at"),
        summaries.get("updated_at"),
        summary.get("updated_at"),
    ):
        text = _text(value, 40)
        if parse_stamp(text):
            return text
    latest = ""
    latest_stamp = None
    for feature in source.get("features") or []:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties") if isinstance(feature.get("properties"), dict) else feature
        stamp = parse_stamp(props.get("timestamp") or props.get("published") or feature.get("timestamp"))
        if stamp is not None and (latest_stamp is None or stamp > latest_stamp):
            latest_stamp = stamp
            latest = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
    return latest


def live_area_status(live: dict[str, Any] | None) -> dict[str, Any]:
    payload = live if isinstance(live, dict) else {}
    checked = payload.get("last_polled_at_uk") or payload.get("last_checked_uk") or ""
    events = [item for item in (payload.get("events") or []) if isinstance(item, dict)]
    operational = [item for item in (payload.get("operational") or []) if isinstance(item, dict)]
    status = {}
    for area_id, name in AREAS:
        if area_id == "hormuz":
            continue
        count = sum(1 for item in events if area_id in (item.get("areas") or []))
        op_count = sum(1 for item in operational if area_id in (item.get("areas") or []))
        status[area_id] = {
            "id": area_id,
            "name": name,
            "count": count,
            "operational_count": op_count,
            "last_checked_uk": checked,
            "state": "live" if count else "quiet",
            "label": (str(count) + " live item" + ("" if count == 1 else "s")) if count else "No new live items",
        }
    return status


def _cuba_coordinates_ok(point: tuple[float, float] | None) -> bool:
    if point is None:
        return True
    lat, lng = point
    return 19.5 <= lat <= 23.5 and -85.2 <= lng <= -73.8


def _lebanon_coordinates_ok(point: tuple[float, float] | None) -> bool:
    if point is None:
        return True
    lat, lng = point
    return 33.05 <= lat <= 34.70 and 35.05 <= lng <= 36.65


def _uganda_coordinates_ok(point: tuple[float, float] | None) -> bool:
    if point is None:
        return True
    lat, lng = point
    return -1.50 <= lat <= 4.30 and 29.50 <= lng <= 35.10


def _kenya_coordinates_ok(point: tuple[float, float] | None) -> bool:
    if point is None:
        return True
    lat, lng = point
    return -4.8 <= lat <= 5.6 and 33.8 <= lng <= 41.95


def location_precision_label(value: object) -> str:
    text = _text(value, 40).lower()
    if not text:
        return ""
    if text in {"exact", "exact site"}:
        return "Exact"
    if text in {"city / area", "city / governorate", "town", "town-level"}:
        return "Town-level"
    if "country" in text or "area" in text or "region" in text or "fallback" in text:
        return "Area-level"
    return ""


def broad_location(value: object) -> bool:
    return location_precision_label(value) == "Area-level"


KENYA_TOWNS = (
    "nairobi", "mombasa", "kisumu", "nakuru", "eldoret", "mandera", "wajir",
    "garissa", "dadaab", "lamu", "moyale", "marsabit", "isiolo", "lodwar",
    "kakuma", "bungoma", "machakos", "elwak", "liboi", "hulugho",
)
KENYA_BROAD = (
    "kenya", "kenyan", "turkana", "west pokot", "baringo", "samburu",
    "laikipia", "north rift", "boni",
)


def kenya_live_precision(event: dict[str, Any]) -> str:
    haystack = _geography_haystack(event)
    town = any(_has_phrase(haystack, phrase) for phrase in KENYA_TOWNS)
    broad = any(_has_phrase(haystack, phrase) for phrase in KENYA_BROAD)
    labelled = location_precision_label(event.get("geo_precision"))
    if town and labelled == "Exact":
        return "Exact"
    if town:
        return "Town-level"
    if labelled == "Area-level" or broad or labelled == "Exact":
        return "Area-level"
    return labelled


NEW_COUNTRY_BOUNDS = {
    "ethiopia": (3.2, 15.1, 32.8, 48.2),
    "cameroon": (1.5, 13.3, 8.3, 16.4),
    "cotedivoire": (4.1, 11.0, -8.8, -2.3),
    "senegal": (12.1, 16.9, -17.8, -11.1),
    "madagascar": (-25.8, -11.7, 43.0, 50.7),
    "egypt": (21.8, 31.9, 24.5, 37.1),
    "nigeria": (4.0, 14.1, 2.5, 14.9),
    "benin": (6.0, 12.6, 0.6, 4.0),
    "rwanda": (-3.1, -0.9, 28.6, 31.1),
    "ukraine": (44.1, 52.6, 22.0, 40.4),
    "iran": (25.0, 39.8, 44.0, 63.4),
    "israel": (29.45, 33.35, 34.2, 35.9),
}


AREA_COUNTRY_BOUNDS = {
    "syria": (32.2, 37.4, 35.5, 42.4),
    "dez": (34.4, 36.0, 39.6, 41.3),
    "iraq": (29.0, 37.4, 38.7, 48.8),
    "sudan": (8.5, 22.2, 21.8, 38.6),
    "mali": (4.1, 25.0, -8.8, 4.3),
    "saudi": (16.3, 32.2, 34.5, 55.7),
    "cuba": (19.5, 23.5, -85.2, -73.8),
    "lebanon": (33.05, 34.70, 35.05, 36.65),
    "uganda": (-1.50, 4.30, 29.50, 35.10),
    "kenya": (-4.8, 5.6, 33.8, 41.95),
    **NEW_COUNTRY_BOUNDS,
}


def new_country_coordinates_ok(area_id: str, point: tuple[float, float] | None) -> bool:
    if point is None or area_id not in NEW_COUNTRY_BOUNDS:
        return True
    south, north, west, east = NEW_COUNTRY_BOUNDS[area_id]
    lat, lng = point
    return south <= lat <= north and west <= lng <= east


def area_coordinates_ok(area_id: str, point: tuple[float, float] | None) -> bool:
    if point is None or area_id not in AREA_COUNTRY_BOUNDS:
        return True
    south, north, west, east = AREA_COUNTRY_BOUNDS[area_id]
    lat, lng = point
    return south <= lat <= north and west <= lng <= east


def _feature_point(feature: dict[str, Any]) -> tuple[float, float] | None:
    geometry = feature.get("geometry") or {}
    coords = geometry.get("coordinates")
    if geometry.get("type") != "Point" or not isinstance(coords, list) or len(coords) < 2:
        return None
    try:
        lng = float(coords[0])
        lat = float(coords[1])
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return lat, lng


def _live_features_from_payload(payload: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    features = payload.get("features") if isinstance(payload.get("features"), list) else []
    return [item for item in features if isinstance(item, dict)]


def _stored_osint_features() -> list[dict[str, Any]]:
    """Read stored OSINT rows when the 72-hour live window is empty."""
    features: list[dict[str, Any]] = []
    try:
        import serve_map

        features.extend(item for item in (serve_map.combined_features() or []) if isinstance(item, dict))
    except Exception:
        pass
    try:
        import global_feeds

        features.extend(item for item in (global_feeds.features() or []) if isinstance(item, dict))
    except Exception:
        pass
    return features


def live_source_url(props: dict[str, Any] | None) -> str:
    """Read the first http(s) source URL from a live-map feature."""
    item = props if isinstance(props, dict) else {}
    for key in ("source_url", "url", "link", "source"):
        value = _text(item.get(key), 400)
        if value.startswith("https://") or value.startswith("http://"):
            return value
    return ""


def _keep_area_despite_coordinates(event: dict[str, Any], area_id: str) -> bool:
    geo = geography_areas(event)
    return area_id in geo


def _live_source_payload() -> dict[str, Any]:
    import serve_map

    payload = serve_map.data_response() or {}
    return payload if isinstance(payload, dict) else {}


def _stored_live_source_payload() -> dict[str, Any]:
    """Read the last stored live-map snapshot. Do not poll feeds or rebuild."""
    import serve_map

    cached = serve_map._load_snapshot()
    if isinstance(cached, dict):
        return cached
    try:
        payload = serve_map._lightweight_data_payload()
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _build_live_reported_events(limit: int = 40, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Read the existing OSINT snapshot and keep covered-area events only."""
    if payload is None:
        payload = {}
        try:
            payload = _live_source_payload()
        except Exception as exc:
            return {
                "ok": False,
                "label": "Unverified reported events",
                "message": "The live reported-events feed could not be read.",
                "events": [],
                "operational": [],
                "last_polled_at": "",
                "summaries": {},
                "stale": True,
                "error": exc.__class__.__name__,
            }
    try:
        payload = payload if isinstance(payload, dict) else {}
    except Exception as exc:
        return {
            "ok": False,
            "label": "Unverified reported events",
            "message": "The live reported-events feed could not be read.",
            "events": [],
            "operational": [],
            "last_polled_at": "",
            "summaries": {},
            "stale": True,
            "error": exc.__class__.__name__,
        }

    features = _live_features_from_payload(payload)
    if not features:
        features = _stored_osint_features()
    events_out: list[dict[str, Any]] = []
    operational_out: list[dict[str, Any]] = []
    for feature in features:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
        areas = classify_live_event(props)
        point = _feature_point(feature)
        if "cuba" in areas and not _cuba_coordinates_ok(point) and not _keep_area_despite_coordinates(props, "cuba"):
            areas = [area_id for area_id in areas if area_id != "cuba"]
        if "lebanon" in areas and not _lebanon_coordinates_ok(point) and not _keep_area_despite_coordinates(props, "lebanon"):
            areas = [area_id for area_id in areas if area_id != "lebanon"]
        if "uganda" in areas and not _uganda_coordinates_ok(point) and not _keep_area_despite_coordinates(props, "uganda"):
            areas = [area_id for area_id in areas if area_id != "uganda"]
        if "kenya" in areas and not _kenya_coordinates_ok(point) and not _keep_area_despite_coordinates(props, "kenya"):
            areas = [area_id for area_id in areas if area_id != "kenya"]
        areas = [
            area_id for area_id in areas
            if area_id not in NEW_COUNTRY_BOUNDS
            or new_country_coordinates_ok(area_id, point)
            or _keep_area_despite_coordinates(props, area_id)
        ]
        if not areas:
            continue
        title = _text(props.get("title") or props.get("summary"), 240)
        if not title:
            continue
        source_url = live_source_url(props)
        primary = primary_area_id(areas)
        source_country = _text(props.get("country") or props.get("region"), 80)
        row = {
            "id": _text(source_url or title, 80),
            "title": title,
            "summary": _text(props.get("summary"), 280),
            "place": _text(props.get("location_name") or props.get("place") or area_display_name(primary) or source_country, MAX_LABEL),
            "country": area_display_name(primary) or source_country,
            "source_country": source_country,
            "governorate": _text(props.get("governorate"), 80),
            "category": _text(props.get("category"), 80),
            "severity": _text(props.get("severity") or props.get("rating"), 40),
            "timestamp": _text(props.get("timestamp"), 40),
            "source_name": _text(
                props.get("source_name")
                or props.get("source_label")
                or ("" if source_url and _text(props.get("source"), 400) == source_url else props.get("source")),
                120,
            ),
            "source_url": source_url,
            "sources": int(props.get("corroboration_count") or 1),
            "areas": areas,
            "area_name": area_display_name(primary),
            "lat": point[0] if point else None,
            "lng": point[1] if point else None,
            "geo_precision": _text(props.get("geo_precision"), 40),
            "location_precision": location_precision_label(props.get("geo_precision")),
            "layer": "unverified",
            "label": "Unverified reported event",
        }
        if "kenya" in areas:
            precision = kenya_live_precision(props)
            row["location_precision"] = precision
            if precision == "Area-level" or not _kenya_coordinates_ok(point):
                row["lat"] = None
                row["lng"] = None
        section = operational_category(props)
        if is_security_live_event(props):
            events_out.append(row)
            if section == "protests":
                operational_out.append({**row, "section": section})
            continue
        if section:
            operational_out.append({**row, "section": section})
    events_out.sort(key=lambda item: item.get("timestamp") or "", reverse=True)
    last_polled = _live_map_stamp(payload)
    polled_at = parse_stamp(last_polled)
    stale = True
    if polled_at is not None:
        stale = _now() - polled_at > LIVE_STALE_AFTER
    checked_uk = format_uk(polled_at) if polled_at else format_uk(_now())
    result = {
        "ok": True,
        "label": "Unverified reported events",
        "message": "Unverified reported events from the live OSINT feed. These are not desk findings.",
        "events": events_out[:limit],
        "operational": operational_out[:limit],
        "count": len(events_out),
        "last_polled_at": last_polled,
        "last_polled_at_uk": format_uk(polled_at) if polled_at else "",
        "last_checked_uk": checked_uk,
        "generated_at": _text(payload.get("generated_at"), 40),
        "updated_at": _text(payload.get("updated_at"), 40),
        "summaries": payload.get("summaries") if isinstance(payload.get("summaries"), dict) else {},
        "stale": stale if events_out or last_polled else True,
    }
    result["by_area"] = live_area_status(result)
    return result


def live_reported_events(limit: int = 40) -> dict[str, Any]:
    """Return classified live events, serving a recent cache and never replacing a populated feed with an empty poll."""
    global _LAST_GOOD_LIVE
    now = time.time()
    with _LIVE_LOCK:
        cached = _LIVE_CACHE.get("payload")
        if (
            isinstance(cached, dict)
            and _LIVE_CACHE.get("limit") == limit
            and now - float(_LIVE_CACHE.get("at") or 0) < LIVE_CACHE_TTL
        ):
            return copy.deepcopy(cached)
    fresh = _build_live_reported_events(limit=limit)
    with _LIVE_LOCK:
        if live_payload_populated(fresh):
            _LAST_GOOD_LIVE = copy.deepcopy(fresh)
            _LIVE_CACHE["payload"] = copy.deepcopy(fresh)
            _LIVE_CACHE["at"] = time.time()
            _LIVE_CACHE["limit"] = limit
            return copy.deepcopy(fresh)
        if live_payload_populated(_LAST_GOOD_LIVE):
            kept = copy.deepcopy(_LAST_GOOD_LIVE)
            kept["stale"] = True
            kept["kept_previous"] = True
            if fresh.get("last_checked_uk"):
                kept["last_checked_uk"] = fresh.get("last_checked_uk")
            kept["by_area"] = live_area_status(kept)
            _LIVE_CACHE["payload"] = copy.deepcopy(kept)
            _LIVE_CACHE["at"] = time.time()
            _LIVE_CACHE["limit"] = limit
            return kept
        _LIVE_CACHE["payload"] = copy.deepcopy(fresh)
        _LIVE_CACHE["at"] = time.time()
        _LIVE_CACHE["limit"] = limit
        return copy.deepcopy(fresh)


def _copy_live_payload(payload: dict[str, Any]) -> dict[str, Any]:
    copied = dict(payload)
    copied["events"] = [dict(item) for item in payload.get("events") or [] if isinstance(item, dict)]
    copied["operational"] = [dict(item) for item in payload.get("operational") or [] if isinstance(item, dict)]
    return copied


def stored_live_reported_events(limit: int = 80) -> dict[str, Any]:
    """Return live events from the stored snapshot only. Never polls or rebuilds."""
    try:
        payload = _stored_live_source_payload()
    except Exception as exc:
        return {
            "ok": False,
            "label": "Unverified reported events",
            "message": "The stored live snapshot could not be read.",
            "events": [],
            "operational": [],
            "last_polled_at": "",
            "stale": True,
            "error": exc.__class__.__name__,
        }
    stamp = ""
    if isinstance(payload, dict):
        stamp = str(payload.get("generated_at") or payload.get("updated_at") or payload.get("last_polled_at") or "")
    cache_key = ""
    if stamp:
        features = payload.get("features") if isinstance(payload.get("features"), list) else []
        cache_key = stamp + ":" + str(len(features)) + ":" + str(limit)
        with _LIVE_LOCK:
            cached = _STORED_LIVE_CACHE.get("payload")
            if cached is not None and _STORED_LIVE_CACHE.get("key") == cache_key:
                return _copy_live_payload(cached)
    built = _build_live_reported_events(limit=limit, payload=payload)
    if cache_key:
        with _LIVE_LOCK:
            _STORED_LIVE_CACHE["key"] = cache_key
            _STORED_LIVE_CACHE["payload"] = _copy_live_payload(built)
    return _copy_live_payload(built)


def dashboard_payload(tenant: str = "emerald") -> dict[str, Any]:
    slug = (tenant or "emerald").strip().lower() or "emerald"
    stored = portal_store.get_ops_snapshot(slug)
    snapshot = stored if stored else empty_snapshot()
    has_desk = snapshot_has_desk_data(stored)
    as_of = parse_stamp(snapshot.get("as_of")) or parse_stamp(snapshot.get("updated_at"))
    desk_stale = True
    if has_desk and as_of is not None:
        desk_stale = _now() - as_of > DESK_STALE_AFTER
    live = stored_live_reported_events()
    now = _now()
    records = portal_records.display_payload(slug)
    desks = []
    source_desks = (snapshot.get("desks") if has_desk else []) or []
    for desk in source_desks:
        row = dict(desk)
        matched = portal_records.match_sent_item(desk.get("desk"), records)
        if matched:
            row["record_only"] = True
            row["sent_item"] = matched.get("item") or ""
            row["document"] = matched.get("document") or ""
            row["sender"] = matched.get("sender") or ""
            row["sends"] = matched.get("sends") or []
            latest = None
            dated = [item for item in (matched.get("sends") or []) if item.get("sent_at")]
            if dated:
                latest = max(dated, key=lambda item: item.get("sent_at") or "")
            elif matched.get("sends"):
                latest = matched["sends"][-1]
            row["latest_send"] = latest or {}
        desks.append(row)
    display_snapshot = dict(snapshot if has_desk else empty_snapshot())
    if has_desk:
        display_snapshot["desks"] = desks
    payload = {
        "ok": True,
        "tenant": slug,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_at_uk": format_uk(now),
        "generated_at_damascus": format_damascus(now),
        "has_desk_data": has_desk,
        "desk_message": (
            ""
            if has_desk
            else "No desk snapshot has been ingested yet. Verified desk findings will appear here after an authenticated ingest."
        ),
        "desk_stale": desk_stale if has_desk else False,
        "live_stale": bool(live.get("stale")),
        "stale": (desk_stale if has_desk else False) or bool(live.get("stale")),
        "snapshot": display_snapshot,
        "areas": [{"id": area_id, "name": name} for area_id, name in AREAS],
        "live": live,
        "records": records,
        "refresh_seconds": 30,
    }
    try:
        import portal_global

        payload = portal_global.attach_dashboard(payload, slug)
    except Exception:
        payload["global_view_enabled"] = False
    return payload
