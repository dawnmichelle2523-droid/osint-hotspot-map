"""Client operations-room payload and library visibility.

The showcase is read-only. It never sends email, publishes to the client
library, or creates subscribers. Hidden library documents stay hidden on
listing and file download.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import portal_config
import portal_library as document_library
import portal_ops
import portal_ratings
import portal_records
import portal_store
import syria_governorates

RATING_MAP = {
    "low": "LOW",
    "medium": "MEDIUM",
    "moderate": "MEDIUM",
    "caution": "MEDIUM",
    "elevated": "MEDIUM",
    "high": "HIGH",
    "severe": "EXTREME",
    "critical": "EXTREME",
    "extreme": "EXTREME",
    "extreme / critical": "EXTREME",
    "extreme/critical": "EXTREME",
}

BANNED_PATTERNS = (
    (re.compile(r"\bclaude\b", re.I), "the drafting tool"),
    (re.compile(r"intel mapper", re.I), "the mapping tool"),
    (re.compile(r"\bmapbox\b", re.I), "the map"),
    (re.compile(r"\besri\b", re.I), "the map"),
    (re.compile(r"\bcarto\b", re.I), "the map"),
    (re.compile(r"/workspace\S*", re.I), ""),
    (re.compile(r"\bM20\b"), ""),
    (re.compile(r"desk notes", re.I), "daily brief"),
    (re.compile(r"militia\w*", re.I), "armed group"),
    (re.compile(r"terror\w*", re.I), "security threat"),
    (re.compile(r"iran-backed", re.I), "aligned"),
    (re.compile(r"ceasefire", re.I), "pause in fighting"),
    (re.compile(r"occupied", re.I), "held"),
    (re.compile(r"\bregime\b", re.I), "authorities"),
    (re.compile(r"militants?", re.I), "armed fighters"),
    (re.compile(r"rebels?", re.I), "armed opposition"),
    (re.compile(r"saudi-led", re.I), "coalition"),
    (re.compile(r"aggression", re.I), "attack"),
    (re.compile(r"eliminated", re.I), "killed"),
    (re.compile(r"violat\w*", re.I), "breach"),
    (re.compile(r"extremist\w*", re.I), "armed attack"),
    (re.compile(r"genocid\w*", re.I), "mass killing"),
    (re.compile(r"hostilities", re.I), "fighting"),
)

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
PATH_RE = re.compile(r"(?:/workspace|/home|/tmp|/var|/opt)[^\s]*", re.I)
MAX_TEXT = 800


class OpsRoomError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _text(value: object, limit: int = MAX_TEXT) -> str:
    return " ".join(str(value or "").split())[:limit]


GMT_TIME_RE = re.compile(r"\b(\d{1,2}:\d{2})\s*GMT\b", re.I)
GMT_RE = re.compile(r"\bGMT\b", re.I)


def sanitize_text(value: object, limit: int = MAX_TEXT) -> str:
    text = _text(value, limit * 2)
    text = EMAIL_RE.sub("", text)
    text = PATH_RE.sub("", text)
    text = GMT_TIME_RE.sub(r"\1 UK", text)
    text = GMT_RE.sub("UK time", text)
    for pattern, replacement in BANNED_PATTERNS:
        text = pattern.sub(replacement, text)
    return " ".join(text.split())[:limit]


def map_rating(value: object) -> str:
    raw = _text(value, 40)
    if not raw:
        return ""
    key = raw.lower()
    if key in {"no rating stated", "none", "n/a"}:
        return ""
    if key in RATING_MAP:
        return RATING_MAP[key]
    for token, mapped in (
        ("extreme", "EXTREME"),
        ("critical", "EXTREME"),
        ("severe", "EXTREME"),
        ("high", "HIGH"),
        ("elevated", "MEDIUM"),
        ("caution", "MEDIUM"),
        ("moderate", "MEDIUM"),
        ("medium", "MEDIUM"),
        ("low", "LOW"),
    ):
        if token in key:
            return mapped
    return raw.upper()


def _stamp(value: object) -> datetime | None:
    return portal_ops.parse_stamp(value)


def _newer(left: object, right: object) -> bool:
    a = _stamp(left)
    b = _stamp(right)
    if a is None:
        return False
    if b is None:
        return True
    return a > b


FORECAST_SYMBOLS = {
    "rain",
    "fog",
    "heat",
    "wind",
    "protest",
    "fuel",
    "building",
    "crowd",
    "warning",
    "health",
    "traffic",
    "holiday",
    "office",
    "security",
}


def _forecast_level(value: object) -> str:
    raw = _text(value, 40).upper()
    if raw in {"CAUTION", "HIGH CAUTION", "HIGHEST RISK", "LOW", "MEDIUM", "HIGH", "EXTREME"}:
        return raw
    mapped = map_rating(value)
    if mapped == "MEDIUM":
        return "CAUTION"
    if mapped == "HIGH":
        return "HIGH CAUTION"
    if mapped == "EXTREME":
        return "HIGHEST RISK"
    if mapped == "LOW":
        return "LOW"
    return raw


def _clean_forecast(raw: object) -> dict[str, Any]:
    source = raw if isinstance(raw, dict) else {}
    days = []
    for item in source.get("days") or []:
        if not isinstance(item, dict):
            continue
        label = sanitize_text(item.get("label") or item.get("date"), 40)
        if not label:
            continue
        bullets = []
        for bullet in item.get("items") or []:
            if isinstance(bullet, str):
                text = sanitize_text(bullet, 180)
                symbol = ""
            elif isinstance(bullet, dict):
                text = sanitize_text(bullet.get("text") or bullet.get("title"), 180)
                symbol = _text(bullet.get("symbol"), 20).lower()
            else:
                continue
            if not text:
                continue
            bullets.append({"text": text, "symbol": symbol if symbol in FORECAST_SYMBOLS else ""})
        days.append(
            {
                "date": sanitize_text(item.get("date"), 20),
                "label": label,
                "level": _forecast_level(item.get("level") or item.get("rating")),
                "items": bullets,
                "areas": sanitize_text(item.get("areas"), 160),
                "advice": sanitize_text(item.get("advice"), 240),
            }
        )
    if not days and not sanitize_text(source.get("bottom_line"), 600):
        return {}
    return {
        "title": sanitize_text(source.get("title"), 80) or "The week on a page",
        "period": sanitize_text(source.get("period"), 80),
        "timezone_label": sanitize_text(source.get("timezone_label"), 40),
        "bottom_line": sanitize_text(source.get("bottom_line"), 600),
        "days": days,
    }


def _clean_area(area_id: str, raw: dict[str, Any] | None) -> dict[str, Any]:
    source = raw if isinstance(raw, dict) else {}
    empty = portal_ops._empty_area(area_id)
    area = dict(empty)
    area["rating"] = map_rating(source.get("rating"))
    area["rating_note"] = sanitize_text(source.get("rating_note"), portal_ops.MAX_RATING_NOTE)
    area["trend_label"] = sanitize_text(source.get("trend_label"), 80)
    area["judgements"] = [sanitize_text(item, 400) for item in (source.get("judgements") or []) if sanitize_text(item, 400)]
    area["outlook"] = sanitize_text(source.get("outlook"), 600)
    ratings = []
    for item in source.get("ratings") or []:
        if not isinstance(item, dict):
            continue
        ratings.append(
            {
                "place": sanitize_text(item.get("place"), 160),
                "rating": map_rating(item.get("rating")),
                "change": sanitize_text(item.get("change"), 240),
                "source": sanitize_text(item.get("source"), 160),
            }
        )
    area["ratings"] = [item for item in ratings if item["place"] or item["rating"]]
    headlines = []
    for item in source.get("headlines") or []:
        if not isinstance(item, dict):
            continue
        title = sanitize_text(item.get("title"), 180)
        if not title:
            continue
        headlines.append(
            {
                "title": title,
                "detail": sanitize_text(item.get("detail")),
                "source": sanitize_text(item.get("source"), 160),
            }
        )
    area["headlines"] = headlines
    counts = []
    for item in source.get("counts") or []:
        if not isinstance(item, dict):
            continue
        measure = sanitize_text(item.get("measure"), 160)
        value = sanitize_text(item.get("value"), 160)
        if not measure and not value:
            continue
        row = {"measure": measure, "value": value, "source": sanitize_text(item.get("source"), 160)}
        if item.get("numeric") is not None:
            try:
                row["numeric"] = float(item.get("numeric"))
            except (TypeError, ValueError):
                pass
        counts.append(row)
    area["counts"] = counts
    trend = []
    for item in source.get("trend") or []:
        if not isinstance(item, dict):
            continue
        label = sanitize_text(item.get("label"), 40)
        try:
            value = float(item.get("value"))
        except (TypeError, ValueError):
            continue
        if label:
            trend.append({"label": label, "value": value})
    area["trend"] = trend
    pins = []
    for item in source.get("pins") or []:
        cleaned = portal_ops._clean_pin(item, area_id)
        if not cleaned:
            continue
        cleaned["label"] = sanitize_text(cleaned.get("label"), 160)
        cleaned["detail"] = sanitize_text(cleaned.get("detail"))
        cleaned["kind"] = sanitize_text(cleaned.get("kind"), 80)
        cleaned["rating"] = map_rating(cleaned.get("rating") or item.get("rating"))
        cleaned["timestamp"] = sanitize_text(cleaned.get("timestamp") or item.get("timestamp") or item.get("date"), 40)
        cleaned["place"] = sanitize_text(cleaned.get("place") or item.get("place") or item.get("location"), 160)
        cleaned["governorate"] = sanitize_text(item.get("governorate") or cleaned.get("governorate"), 80)
        cleaned["summary"] = sanitize_text(cleaned.get("summary") or cleaned.get("detail") or item.get("summary"), 400)
        cleaned["source_name"] = sanitize_text(cleaned.get("source_name") or item.get("source_name") or item.get("source"), 120)
        cleaned["source_url"] = safe_http_url(cleaned.get("source_url") or item.get("source_url") or item.get("url"))
        pins.append(cleaned)
    area["pins"] = pins
    area["tickers"] = _clean_tickers(source.get("tickers") or source.get("operational_feeds"))
    triggers = []
    for item in source.get("triggers") or []:
        if not isinstance(item, dict):
            continue
        trigger = sanitize_text(item.get("trigger"))
        if not trigger:
            continue
        triggers.append(
            {
                "place": sanitize_text(item.get("place"), 160),
                "trigger": trigger,
                "status": sanitize_text(item.get("status"), 160),
            }
        )
    area["triggers"] = triggers
    air = []
    for item in source.get("air") or []:
        if not isinstance(item, dict):
            continue
        place = sanitize_text(item.get("place"), 160)
        if not place:
            continue
        air.append(
            {
                "place": place,
                "status": sanitize_text(item.get("status"), 40),
                "detail": sanitize_text(item.get("detail")),
            }
        )
    area["air"] = air
    area["updated_at"] = _text(source.get("updated_at"), 40)
    area["score"] = source.get("score") if isinstance(source.get("score"), (int, float)) else None
    area["score_note"] = sanitize_text(source.get("score_note"), 160)
    area["movement"] = sanitize_text(source.get("movement"), 600)
    area["emerald_view"] = sanitize_text(source.get("emerald_view"), 600)
    area["watch"] = [
        {
            "place": sanitize_text(item.get("place"), 80),
            "detail": sanitize_text(item.get("detail"), 240),
        }
        for item in (source.get("watch") or [])
        if isinstance(item, dict) and sanitize_text(item.get("detail") or item.get("place"), 240)
    ]
    vitals = []
    for item in source.get("vitals") or []:
        if not isinstance(item, dict):
            continue
        label = sanitize_text(item.get("label"), 80)
        value = sanitize_text(item.get("value"), 40)
        if not label or value == "":
            continue
        vitals.append(
            {
                "label": label,
                "value": value,
                "delta": sanitize_text(item.get("delta"), 80),
                "delta_tone": sanitize_text(item.get("delta_tone"), 20) or "steady",
                "detail": sanitize_text(item.get("detail"), 240),
                "bars": [
                    {"label": sanitize_text(bar.get("label"), 40), "value": float(bar.get("value") or 0)}
                    for bar in (item.get("bars") or [])
                    if isinstance(bar, dict)
                ],
                "spark": [float(point) for point in (item.get("spark") or []) if isinstance(point, (int, float))],
            }
        )
    area["vitals"] = vitals
    area["places"] = [
        {
            "name": sanitize_text(item.get("name"), 80),
            "rating": map_rating(item.get("rating")),
            "trend": sanitize_text(item.get("trend"), 40),
            "trend_tone": sanitize_text(item.get("trend_tone"), 20) or "steady",
            "detail": sanitize_text(item.get("detail"), 240),
            "count": item.get("count"),
            "spark": [float(point) for point in (item.get("spark") or []) if isinstance(point, (int, float))],
        }
        for item in (source.get("places") or [])
        if isinstance(item, dict) and sanitize_text(item.get("name"), 80)
    ]
    area["threats"] = [
        {
            "name": sanitize_text(item.get("name"), 120),
            "score": item.get("score"),
            "level": map_rating(item.get("level")) or sanitize_text(item.get("level"), 40),
            "detail": sanitize_text(item.get("detail"), 240),
        }
        for item in (source.get("threats") or [])
        if isinstance(item, dict) and sanitize_text(item.get("name"), 120)
    ]
    area["pulse"] = [
        {
            "time": sanitize_text(item.get("time"), 20),
            "place": sanitize_text(item.get("place"), 80),
            "kind": sanitize_text(item.get("kind"), 40),
            "detail": sanitize_text(item.get("detail"), 240),
            "pin": sanitize_text(item.get("pin"), 12),
        }
        for item in (source.get("pulse") or [])
        if isinstance(item, dict) and sanitize_text(item.get("detail"), 240)
    ]
    area["forecast"] = _clean_forecast(source.get("forecast"))
    area["trend_days"] = [
        {"label": sanitize_text(item.get("label"), 40), "value": float(item.get("value") or 0)}
        for item in (source.get("trend_days") or [])
        if isinstance(item, dict) and sanitize_text(item.get("label"), 40)
    ]
    area["daily_counts"] = _clean_daily_counts(source.get("daily_counts") or source.get("trend_days") or source.get("trend"))
    area["rating_history"] = _clean_rating_history(source.get("rating_history"))
    area["journey"] = _clean_journey(source.get("journey"))
    area["sites"] = _clean_sites(source.get("sites"))
    area["starlink"] = _clean_starlink(source.get("starlink"))
    area["starlink_note"] = sanitize_text(source.get("starlink_note"), 240)
    if area_id == "syria":
        area["governorates"] = _clean_governorates(source)
    return area


STARLINK_STATUSES = (
    "Licensed and on sale",
    "Licensed, not on sale yet",
    "Permit only",
    "Not licensed",
    "Banned",
    "Not confirmed",
)


def _clean_starlink(raw: object) -> list[dict[str, Any]]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise OpsRoomError("starlink must be a list.")
    rows = []
    for item in raw[:12]:
        if not isinstance(item, dict):
            raise OpsRoomError("Each starlink entry must be an object.")
        status = sanitize_text(item.get("status"), 40)
        if status not in STARLINK_STATUSES:
            raise OpsRoomError("Unknown Starlink status.")
        sources = []
        for source in (item.get("sources") or [])[:8]:
            if not isinstance(source, dict):
                continue
            url = safe_http_url(source.get("url"))
            title = sanitize_text(source.get("title"), 160)
            says = sanitize_text(source.get("says"), 280)
            last_updated = sanitize_text(source.get("last_updated"), 40)
            if url and title:
                sources.append({"title": title, "url": url, "says": says, "last_updated": last_updated})
        rows.append(
            {
                "place": sanitize_text(item.get("place"), 80),
                "status": status,
                "summary": sanitize_text(item.get("summary"), 600),
                "bring_in": sanitize_text(item.get("bring_in"), 400),
                "use": sanitize_text(item.get("use"), 400),
                "sea_and_vehicles": sanitize_text(item.get("sea_and_vehicles"), 400),
                "penalties": sanitize_text(item.get("penalties"), 400),
                "practical_risk": sanitize_text(item.get("practical_risk"), 400),
                "what_to_do": sanitize_text(item.get("what_to_do"), 400),
                "confidence": sanitize_text(item.get("confidence"), 40),
                "checked_on": sanitize_text(item.get("checked_on"), 40),
                "sources_last_updated": sanitize_text(item.get("sources_last_updated"), 40),
                "last_checked": sanitize_text(item.get("last_checked"), 40),
                "note": sanitize_text(item.get("note"), 240),
                "sources": sources,
            }
        )
    return rows


def _clean_daily_counts(raw: object) -> list[dict[str, Any]]:
    rows = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        label = sanitize_text(item.get("label") or item.get("date"), 40)
        try:
            value = float(item.get("value"))
        except (TypeError, ValueError):
            continue
        if label:
            rows.append({"label": label, "value": value})
    return rows


def _clean_rating_history(raw: object) -> list[dict[str, Any]]:
    rows = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        rating = map_rating(item.get("rating"))
        stamp = _text(item.get("at") or item.get("when") or item.get("updated_at"), 40)
        if not rating or not stamp:
            continue
        rows.append(
            {
                "rating": rating,
                "previous": map_rating(item.get("previous")),
                "at": stamp,
                "note": sanitize_text(item.get("note"), 160),
            }
        )
    return rows[-40:]


def _clean_journey(raw: object) -> dict[str, Any]:
    source = raw if isinstance(raw, dict) else {}
    hospitals = []
    for item in source.get("hospitals") or []:
        if not isinstance(item, dict):
            continue
        name = sanitize_text(item.get("name"), 160)
        if not name:
            continue
        hospitals.append(
            {
                "name": name,
                "distance": sanitize_text(item.get("distance"), 40),
                "detail": sanitize_text(item.get("detail"), 240),
            }
        )
    contacts = []
    for item in source.get("emergency_contacts") or source.get("contacts") or []:
        if not isinstance(item, dict):
            continue
        label = sanitize_text(item.get("label") or item.get("name"), 80)
        phone = sanitize_text(item.get("phone"), 40)
        if not label and not phone:
            continue
        contacts.append(
            {
                "label": label or "Emergency contact",
                "phone": phone,
                "hours": sanitize_text(item.get("hours"), 40) or "24-hour",
            }
        )
    journey = {
        "primary_airport": sanitize_text(source.get("primary_airport") or source.get("airport"), 160),
        "notam_status": sanitize_text(source.get("notam_status") or source.get("notam"), 80),
        "notam_detail": sanitize_text(source.get("notam_detail"), 400),
        "route_risk": map_rating(source.get("route_risk") or source.get("route_rating")),
        "route_detail": sanitize_text(source.get("route_detail") or source.get("route"), 400),
        "hospitals": hospitals,
        "emergency_contacts": contacts,
    }
    if not any(
        [
            journey["primary_airport"],
            journey["notam_status"],
            journey["notam_detail"],
            journey["route_risk"],
            journey["route_detail"],
            hospitals,
            contacts,
        ]
    ):
        return {}
    return journey


def _clean_sites(raw: object) -> list[dict[str, Any]]:
    rows = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        name = sanitize_text(item.get("name") or item.get("site"), 160)
        if not name:
            continue
        rows.append(
            {
                "name": name,
                "client": sanitize_text(item.get("client"), 120),
                "place": sanitize_text(item.get("place"), 160),
                "detail": sanitize_text(item.get("detail"), 400),
                "rating": map_rating(item.get("rating")),
            }
        )
    return rows


def _carry_area_extras(previous: dict[str, Any], posted: dict[str, Any], cleaned: dict[str, Any]) -> dict[str, Any]:
    prior = previous if isinstance(previous, dict) else {}
    source = posted if isinstance(posted, dict) else {}
    if "rating_history" not in source:
        cleaned["rating_history"] = _clean_rating_history(prior.get("rating_history"))
    if "journey" not in source:
        cleaned["journey"] = _clean_journey(prior.get("journey"))
    if "sites" not in source:
        cleaned["sites"] = _clean_sites(prior.get("sites"))
    if "daily_counts" not in source and not cleaned.get("daily_counts"):
        cleaned["daily_counts"] = _clean_daily_counts(prior.get("daily_counts") or prior.get("trend_days") or prior.get("trend"))
    history = list(cleaned.get("rating_history") or [])
    previous_rating = map_rating(prior.get("rating"))
    new_rating = cleaned.get("rating") or ""
    stamp = cleaned.get("updated_at") or portal_store.utc_now()
    if new_rating and previous_rating and new_rating != previous_rating:
        history.append(
            {
                "rating": new_rating,
                "previous": previous_rating,
                "at": stamp,
                "note": cleaned.get("rating_note") or "",
            }
        )
    elif new_rating and not history:
        history.append({"rating": new_rating, "previous": "", "at": stamp, "note": ""})
    cleaned["rating_history"] = history[-40:]
    if not cleaned.get("updated_at"):
        cleaned["updated_at"] = stamp
    return cleaned


def _clean_governorates(source: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    total_incidents = 0
    for item in _governorate_rows(source.get("governorates")):
        governorate_id = syria_governorates.normalize_governorate(
            item.get("id") or item.get("governorate") or item.get("name") or item.get("place")
        )
        if not governorate_id:
            continue
        rating = map_rating(item.get("rating") or item.get("risk"))
        count = item.get("incident_count")
        if count is None:
            count = item.get("count")
        numeric = None
        if count is not None and count != "":
            try:
                numeric = int(count)
            except (TypeError, ValueError):
                numeric = None
        row = {"id": governorate_id, "name": syria_governorates.governorate_name(governorate_id)}
        if rating:
            row["rating"] = rating
        if numeric is not None and numeric >= 0:
            row["incident_count"] = numeric
        period = sanitize_text(item.get("period"), 80)
        if period:
            row["period"] = period
        if "incidents" in item:
            incidents = _clean_governorate_incidents(item.get("incidents"), governorate_id)
            total_incidents += len(incidents)
            if total_incidents > MAX_GOVERNORATE_INCIDENTS_TOTAL:
                raise OpsRoomError(
                    f"Syria governorates can hold at most {MAX_GOVERNORATE_INCIDENTS_TOTAL} incidents in total."
                )
            row["incidents"] = incidents
        cleaned[governorate_id] = row
    for place in list(source.get("places") or []) + list(source.get("ratings") or []):
        if not isinstance(place, dict):
            continue
        governorate_id = syria_governorates.normalize_governorate(place.get("name") or place.get("place"))
        if not governorate_id:
            continue
        current = dict(cleaned.get(governorate_id) or {"id": governorate_id, "name": syria_governorates.governorate_name(governorate_id)})
        rating = map_rating(place.get("rating"))
        if rating and not current.get("rating"):
            current["rating"] = rating
        count = place.get("count")
        if current.get("incident_count") is None and count is not None and count != "":
            try:
                current["incident_count"] = int(count)
            except (TypeError, ValueError):
                pass
        cleaned[governorate_id] = current
    return cleaned


def _clean_assessment(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    area_id = portal_ops._area_id(raw.get("area") or raw.get("id"))
    if not area_id:
        return None
    register = []
    for item in raw.get("register") or []:
        if not isinstance(item, dict):
            continue
        risk = sanitize_text(item.get("risk"), 240)
        if not risk:
            continue
        register.append(
            {
                "id": sanitize_text(item.get("id"), 12),
                "risk": risk,
                "before": sanitize_text(item.get("before"), 40),
                "controls": sanitize_text(item.get("controls"), 400),
                "after": sanitize_text(item.get("after"), 40),
                "likelihood": item.get("likelihood"),
                "impact": item.get("impact"),
            }
        )
    matrix = []
    for item in raw.get("matrix") or []:
        if not isinstance(item, dict):
            continue
        matrix.append(
            {
                "threat": sanitize_text(item.get("threat"), 160),
                "rating": sanitize_text(item.get("rating"), 40),
                "trend": sanitize_text(item.get("trend"), 40),
                "areas": sanitize_text(item.get("areas"), 240),
            }
        )
    return {
        "area": area_id,
        "title": sanitize_text(raw.get("title"), 180),
        "reference": sanitize_text(raw.get("reference"), 80),
        "revision": sanitize_text(raw.get("revision"), 40),
        "issued": sanitize_text(raw.get("issued"), 80),
        "overall": map_rating(raw.get("overall")),
        "residual": sanitize_text(raw.get("residual"), 240),
        "trend": sanitize_text(raw.get("trend"), 40),
        "next_update": sanitize_text(raw.get("next_update"), 80),
        "previous_overall": map_rating(raw.get("previous_overall")),
        "summary": sanitize_text(raw.get("summary"), 800),
        "key_risks": [sanitize_text(item, 400) for item in (raw.get("key_risks") or []) if sanitize_text(item, 400)],
        "mitigations": [sanitize_text(item, 400) for item in (raw.get("mitigations") or []) if sanitize_text(item, 400)],
        "register": register,
        "matrix": matrix,
        "regions": [
            {
                "place": sanitize_text(item.get("place"), 160),
                "rating": sanitize_text(item.get("rating"), 40),
                "detail": sanitize_text(item.get("detail"), 400),
            }
            for item in (raw.get("regions") or [])
            if isinstance(item, dict)
        ],
    }


def empty_content() -> dict[str, Any]:
    return {
        "as_of": "",
        "callout": "",
        "areas": {area_id: _clean_area(area_id, {}) for area_id in portal_ops.AREA_IDS},
        "assessments": {},
        "schedule": [],
        "alerts": [],
        "reports": [],
        "flash_alerts": [],
        "updated_at": "",
    }


MAX_GOVERNORATE_INCIDENTS = 80
MAX_GOVERNORATE_INCIDENTS_TOTAL = 400
GOVERNORATE_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
GOVERNORATE_TIME_RE = re.compile(r"^(\d{1,2})[:.](\d{2})$")


def _clean_governorate_incident(raw: object, governorate_id: str, index: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    title = sanitize_text(raw.get("title") or raw.get("label"), 180)
    date = _text(raw.get("date"), 10)
    if not title or not GOVERNORATE_DATE_RE.match(date):
        return None
    row: dict[str, Any] = {
        "id": sanitize_text(raw.get("id"), 80) or f"{governorate_id}-{date}-{index + 1}",
        "date": date,
        "place": sanitize_text(raw.get("place") or raw.get("location"), 160),
        "title": title,
        "detail": sanitize_text(raw.get("detail") or raw.get("summary")),
        "category": sanitize_text(raw.get("category") or raw.get("kind"), 80),
        "source_name": sanitize_text(raw.get("source_name") or raw.get("source"), 120),
        "source_url": safe_http_url(raw.get("source_url") or raw.get("url")),
    }
    time_text = _text(raw.get("time"), 8)
    matched = GOVERNORATE_TIME_RE.match(time_text)
    if matched:
        hour = int(matched.group(1))
        minute = int(matched.group(2))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            row["time"] = f"{hour:02d}.{minute:02d}"
    rating = map_rating(raw.get("rating"))
    if rating in {"LOW", "MEDIUM", "HIGH", "EXTREME"}:
        row["rating"] = rating
    try:
        lat = float(raw.get("lat"))
        lng = float(raw.get("lng"))
    except (TypeError, ValueError):
        lat = lng = None
    if lat is not None and lng is not None and -90 <= lat <= 90 and -180 <= lng <= 180:
        row["lat"] = lat
        row["lng"] = lng
    return row


def _clean_governorate_incidents(raw: object, governorate_id: str) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise OpsRoomError("Governorate incidents must be a JSON array.")
    if len(raw) > MAX_GOVERNORATE_INCIDENTS:
        raise OpsRoomError(
            f"Each governorate can hold at most {MAX_GOVERNORATE_INCIDENTS} incidents."
        )
    rows = []
    seen = set()
    for index, item in enumerate(raw):
        cleaned = _clean_governorate_incident(item, governorate_id, index)
        if not cleaned or cleaned["id"] in seen:
            continue
        seen.add(cleaned["id"])
        rows.append(cleaned)
    rows.sort(key=lambda item: (item.get("date") or "", item.get("time") or "", item.get("id") or ""), reverse=True)
    return rows


def _governorate_rows(raw: object) -> list[dict[str, Any]]:
    rows: list[Any]
    if isinstance(raw, dict):
        rows = []
        for key, value in raw.items():
            item = dict(value) if isinstance(value, dict) else {"rating": value}
            item.setdefault("id", key)
            item.setdefault("name", key)
            rows.append(item)
    elif isinstance(raw, list):
        rows = raw
    else:
        rows = []
    return [item for item in rows if isinstance(item, dict)]


def _merge_governorate_maps(previous: object, posted: object) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for item in _governorate_rows(previous):
        governorate_id = syria_governorates.normalize_governorate(
            item.get("id") or item.get("governorate") or item.get("name") or item.get("place")
        )
        if governorate_id:
            merged[governorate_id] = dict(item)
            merged[governorate_id]["id"] = governorate_id
    if posted is None:
        return merged
    for item in _governorate_rows(posted):
        governorate_id = syria_governorates.normalize_governorate(
            item.get("id") or item.get("governorate") or item.get("name") or item.get("place")
        )
        if not governorate_id:
            continue
        current = dict(merged.get(governorate_id) or {"id": governorate_id})
        for key, value in item.items():
            if key in {"id", "name"}:
                continue
            current[key] = value
        current["id"] = governorate_id
        merged[governorate_id] = current
    return merged


def _restore_governorate_lists(cleaned: dict[str, Any], previous: dict[str, Any]) -> None:
    prior = previous.get("governorates") if isinstance(previous.get("governorates"), dict) else {}
    current = cleaned.get("governorates") if isinstance(cleaned.get("governorates"), dict) else {}
    if not prior:
        return
    merged = dict(current)
    for governorate_id, row in prior.items():
        if not isinstance(row, dict):
            continue
        target = dict(merged.get(governorate_id) or {"id": governorate_id, "name": row.get("name") or ""})
        if "incidents" in row:
            target["incidents"] = list(row.get("incidents") or [])
        if row.get("period") and not target.get("period"):
            target["period"] = row.get("period")
        if row.get("rating") and not target.get("rating"):
            target["rating"] = row.get("rating")
        merged[governorate_id] = target
    cleaned["governorates"] = merged


def merge_content(current: dict[str, Any] | None, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise OpsRoomError("The ingest body must be a JSON object.")
    mode = _text(payload.get("mode"), 20).lower() or "merge"
    if mode not in {"merge", "replace"}:
        raise OpsRoomError("mode must be 'merge' or 'replace'.")
    content = empty_content() if mode == "replace" or not current else json.loads(json.dumps(current))
    if "as_of" in payload:
        stamp = portal_ops.parse_stamp(payload.get("as_of"))
        content["as_of"] = stamp.strftime("%Y-%m-%dT%H:%M:%SZ") if stamp else _text(payload.get("as_of"), 40)
    if "callout" in payload:
        content["callout"] = sanitize_text(payload.get("callout"), 800)
    if "schedule" in payload:
        rows = []
        for item in payload.get("schedule") or []:
            if not isinstance(item, dict):
                continue
            run = sanitize_text(item.get("run"), 160)
            if run:
                rows.append(
                    {
                        "run": run,
                        "when": sanitize_text(item.get("when"), 160),
                        "cadence": sanitize_text(item.get("cadence"), 40),
                    }
                )
        content["schedule"] = rows
    if "alerts" in payload:
        rows = []
        for item in payload.get("alerts") or []:
            if not isinstance(item, dict):
                continue
            title = sanitize_text(item.get("title"), 180)
            if title:
                rows.append(
                    {
                        "title": title,
                        "detail": sanitize_text(item.get("detail")),
                        "area": portal_ops._area_id(item.get("area")) or "",
                        "when": sanitize_text(item.get("when"), 80),
                    }
                )
        content["alerts"] = rows
    if "reports" in payload:
        rows = []
        for item in payload.get("reports") or []:
            if not isinstance(item, dict):
                continue
            title = sanitize_text(item.get("title"), 180)
            if title:
                rows.append(item)
        content["reports"] = rows
    areas = payload.get("areas")
    if isinstance(areas, dict):
        for key, value in areas.items():
            area_id = portal_ops._area_id(key)
            if area_id is None:
                raise OpsRoomError(portal_ops.unknown_area_message())
            previous = (content.get("areas") or {}).get(area_id) or {}
            posted = value if isinstance(value, dict) else {}
            combined = dict(previous)
            combined.update(posted)
            if area_id == "syria" and "governorates" in posted:
                combined["governorates"] = _merge_governorate_maps(previous.get("governorates"), posted.get("governorates"))
            cleaned = _clean_area(area_id, combined)
            carried = _carry_area_extras(previous, posted, cleaned)
            if area_id == "syria":
                portal_ratings.keep_stored_ratings(carried, previous)
            content.setdefault("areas", {})[area_id] = carried
    assessments = payload.get("assessments")
    if isinstance(assessments, dict):
        stored = dict(content.get("assessments") or {})
        for key, value in assessments.items():
            cleaned = _clean_assessment(value if isinstance(value, dict) else {"area": key})
            if cleaned:
                stored[cleaned["area"]] = cleaned
        content["assessments"] = stored
    elif isinstance(assessments, list):
        stored = dict(content.get("assessments") or {})
        for item in assessments:
            cleaned = _clean_assessment(item)
            if cleaned:
                stored[cleaned["area"]] = cleaned
        content["assessments"] = stored
    if "flash_alerts" in payload:
        import portal_ops_home

        mode_replace = mode == "replace"
        content["flash_alerts"] = portal_ops_home.merge_flash_alerts(
            [] if mode_replace else content.get("flash_alerts") or [],
            payload.get("flash_alerts"),
            replace=mode_replace,
        )
    content["updated_at"] = portal_store.utc_now()
    return content


def ensure_seeded(tenant: str = "emerald") -> dict[str, Any]:
    slug = (tenant or "emerald").strip().lower() or "emerald"
    stored = portal_store.get_ops_room_content(slug)
    if stored:
        return stored
    return empty_content()


def ingest_content(payload: dict[str, Any], tenant: str = "emerald") -> dict[str, Any]:
    slug = (tenant or payload.get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(slug) is None:
        raise OpsRoomError("Unknown tenant.")
    current = portal_store.get_ops_room_content(slug) or ensure_seeded(slug)
    portal_ratings.ensure_baseline(slug)
    content = merge_content(current, payload)
    content = portal_ratings.sync_stored_content(slug, content)
    portal_store.save_ops_room_content(slug, content)
    return content


def document_visible(document: dict[str, Any] | None, tenant: str) -> bool:
    if not document:
        return False
    hidden = portal_store.hidden_library_ids(tenant)
    return document.get("id") not in hidden


def showcase_document(document: dict[str, Any]) -> dict[str, Any]:
    public = document_library.public_document(document) if "open_path" not in document else dict(document)
    document_id = public["id"]
    public["open_path"] = f"/operations/reports/{document_id}"
    public["file_path"] = f"/portal/api/operations/library/{document_id}/file"
    public["download_path"] = f"/portal/api/operations/library/{document_id}/file?download=1"
    public.pop("note", None)
    return public


def list_showcase_documents(
    tenant: str,
    *,
    region: str | None = None,
    doc_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    query: str | None = None,
    client: str | None = None,
    reports_only: bool = True,
    governorate: str | None = None,
    include_governorates: bool = False,
) -> list[dict[str, Any]]:
    documents = document_library.list_documents(
        tenant,
        region=region,
        doc_type=doc_type,
        date_from=date_from,
        date_to=date_to,
        query=query,
        governorate=governorate,
        include_governorates=include_governorates or bool(governorate),
        limit=5000,
    )
    client_key = _text(client, 120).lower()
    linked = set()
    if reports_only:
        import portal_proposals

        linked = portal_proposals.linked_document_ids(tenant)
    hidden = portal_store.hidden_library_ids(tenant)
    visible = []
    for item in documents:
        if not item or item.get("id") in hidden:
            continue
        doc_type_key = _text(item.get("doc_type"), 40).lower()
        if reports_only and (doc_type_key in {"proposal", "rfq"} or item.get("id") in linked):
            continue
        if client_key:
            item_client = _text(item.get("client"), 120).lower()
            if client_key in {"general", "general issue", "none"}:
                if item_client:
                    continue
            elif item_client != client_key:
                continue
        visible.append(showcase_document(item))
    return visible


def client_sections(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in documents:
        label = _text(item.get("client"), 120) or "General issue"
        groups.setdefault(label, []).append(item)
    sections = []
    for label in sorted(groups, key=lambda value: (value != "General issue", value.lower())):
        sections.append({"client": label, "count": len(groups[label]), "documents": groups[label]})
    return sections


def _overlay_snapshot(content: dict[str, Any], snapshot: dict[str, Any] | None) -> dict[str, Any]:
    if not snapshot or not portal_ops.snapshot_has_desk_data(snapshot):
        return content
    merged = json.loads(json.dumps(content))
    seed_as_of = merged.get("as_of") or merged.get("updated_at")
    snap_as_of = snapshot.get("as_of") or snapshot.get("updated_at")
    if snapshot.get("callout") and _newer(snap_as_of, seed_as_of):
        merged["callout"] = sanitize_text(snapshot.get("callout"), 800)
    if snapshot.get("schedule") and _newer(snap_as_of, seed_as_of):
        merged["schedule"] = [
            {
                "run": sanitize_text(item.get("run"), 160),
                "when": sanitize_text(item.get("when"), 160),
                "cadence": "",
            }
            for item in snapshot.get("schedule") or []
            if isinstance(item, dict)
        ]
    areas = snapshot.get("areas") if isinstance(snapshot.get("areas"), dict) else {}
    for area_id in portal_ops.AREA_IDS:
        raw = areas.get(area_id) if isinstance(areas.get(area_id), dict) else {}
        if not raw:
            continue
        area_stamp = raw.get("updated_at") or snap_as_of
        current = (merged.get("areas") or {}).get(area_id) or {}
        current_stamp = current.get("updated_at") or seed_as_of
        if _newer(area_stamp, current_stamp) or (not current.get("headlines") and raw.get("headlines")):
            cleaned = _clean_area(area_id, raw)
            # A newer snapshot replaces the room only for fields it actually supplies.
            # Empty snapshot values must not blank judgements, outlook, trend labels,
            # or any other room field the snapshot left out.
            for key, value in current.items():
                if key in {"id", "name"}:
                    continue
                if not cleaned.get(key) and value:
                    cleaned[key] = value
            if area_id == "syria":
                cleaned["governorates"] = _clean_governorates(cleaned)
                _restore_governorate_lists(cleaned, current)
            if cleaned.get("rating") and current.get("rating") and cleaned.get("rating") != current.get("rating"):
                history = list(cleaned.get("rating_history") or current.get("rating_history") or [])
                history.append(
                    {
                        "rating": cleaned.get("rating"),
                        "previous": current.get("rating"),
                        "at": area_stamp or portal_store.utc_now(),
                        "note": cleaned.get("rating_note") or "",
                    }
                )
                cleaned["rating_history"] = history[-40:]
            current_tickers = current.get("tickers") if isinstance(current.get("tickers"), dict) else {}
            cleaned_tickers = cleaned.get("tickers") if isinstance(cleaned.get("tickers"), dict) else {}
            current_has_items = any(isinstance(block, dict) and block.get("items") for block in current_tickers.values())
            cleaned_has_items = any(isinstance(block, dict) and block.get("items") for block in cleaned_tickers.values())
            if current_has_items and not cleaned_has_items:
                cleaned["tickers"] = current_tickers
            merged.setdefault("areas", {})[area_id] = cleaned
    if _newer(snap_as_of, seed_as_of):
        merged["as_of"] = snap_as_of
    return merged


def _picture_desks(snapshot: dict[str, Any] | None, tenant: str) -> list[dict[str, Any]]:
    records = portal_records.display_payload(tenant)
    desks = []
    for desk in (snapshot or {}).get("desks") or []:
        if not isinstance(desk, dict):
            continue
        row = {
            "desk": sanitize_text(desk.get("desk"), 160),
            "produced": sanitize_text(desk.get("produced"), 160),
            "outcome": sanitize_text(desk.get("outcome"), 40),
            "detail": sanitize_text(desk.get("detail")),
        }
        matched = portal_records.match_sent_item(desk.get("desk"), records)
        if matched:
            row["document"] = sanitize_text(matched.get("document"), 180)
            latest = None
            dated = [item for item in (matched.get("sends") or []) if item.get("sent_at")]
            if dated:
                latest = max(dated, key=lambda item: item.get("sent_at") or "")
            if latest:
                row["sent_at"] = sanitize_text(latest.get("sent_at"), 40)
        desks.append(row)
    return desks


def safe_http_url(value: object) -> str:
    text = str(value or "").strip()
    if text.startswith("https://") or text.startswith("http://"):
        return text[:400]
    return ""


def _clean_ticker_item(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    title = sanitize_text(raw.get("title"), 180)
    if not title:
        return None
    return {
        "title": title,
        "summary": sanitize_text(raw.get("summary") or raw.get("detail"), 400),
        "source_name": sanitize_text(raw.get("source_name") or raw.get("source"), 120),
        "source_url": safe_http_url(raw.get("source_url") or raw.get("url")),
        "timestamp": sanitize_text(raw.get("timestamp") or raw.get("when"), 40),
        "status": sanitize_text(raw.get("status"), 40),
        "condition": portal_ops.weather_condition(raw),
        "conditions": portal_ops.weather_conditions_for(raw),
    }


def _item_is_sourced(item: dict[str, Any]) -> bool:
    return bool(item.get("source_name") or item.get("source_url"))


def _weather_conditions(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for key, label in portal_ops.WEATHER_CONDITIONS:
        sourced = [
            item
            for item in items
            if key in (item.get("conditions") or []) and _item_is_sourced(item)
        ]
        rows.append(
            {
                "key": key,
                "label": label,
                "status": "Reported" if sourced else "No sourced report",
                "sourced": bool(sourced),
            }
        )
    return rows


def _clean_tickers(raw: object) -> dict[str, Any]:
    source = raw if isinstance(raw, dict) else {}
    cleaned = {}
    for key, label in portal_ops.OPERATIONAL_SECTIONS:
        block = source.get(key) if isinstance(source.get(key), dict) else {}
        items = []
        for item in block.get("items") or []:
            cleaned_item = _clean_ticker_item(item)
            if cleaned_item:
                items.append(cleaned_item)
        cleaned[key] = {
            "key": key,
            "label": label,
            "status": sanitize_text(block.get("status"), 40) or ("Steady" if not items else "Updated"),
            "items": items,
        }
        if key == "weather":
            cleaned[key]["conditions"] = _weather_conditions(items)
    return cleaned


LIVE_TICKER_MAX_AGE = timedelta(days=7)


def _ticker_title_key(value: object) -> str:
    return " ".join(str(value or "").lower().split())


def _live_item_stamp(value: object) -> datetime | None:
    parsed = portal_ops.parse_stamp(value)
    if parsed is not None:
        return parsed
    text = " ".join(str(value or "").split())
    if not text:
        return None
    try:
        from email.utils import parsedate_to_datetime
        moment = parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _live_ticker_item_allowed(item: dict[str, Any], area_id: str, desk_titles: set[str], now: datetime) -> bool:
    title_key = _ticker_title_key(item.get("title"))
    if title_key and title_key in desk_titles:
        return False
    stamp = _live_item_stamp(item.get("timestamp"))
    if stamp is not None and now - stamp > LIVE_TICKER_MAX_AGE:
        return False
    lat, lng = item.get("lat"), item.get("lng")
    try:
        point = (float(lat), float(lng)) if lat is not None and lng is not None else None
    except (TypeError, ValueError):
        point = None
    if area_id not in portal_ops.REGIONAL_TICKER_AREAS and not portal_ops.area_coordinates_ok(area_id, point):
        return False
    return True


def _sanitize_live(live: dict[str, Any]) -> dict[str, Any]:
    events = []
    operational = []
    seen_events: set[str] = set()
    seen_operational: set[str] = set()
    for item in list(live.get("events") or []) + list(live.get("operational") or []):
        if not isinstance(item, dict):
            continue
        section = portal_ops.operational_category(item) or sanitize_text(item.get("section"), 40)
        cleaned = {
            "id": sanitize_text(item.get("id"), 80),
            "title": sanitize_text(item.get("title"), 240),
            "summary": sanitize_text(item.get("summary"), 280),
            "place": sanitize_text(item.get("place"), 160),
            "country": sanitize_text(item.get("country") or item.get("area_name"), 80),
            "area_name": sanitize_text(item.get("area_name") or item.get("country"), 80),
            "category": sanitize_text(item.get("category"), 80),
            "rating": map_rating(item.get("rating") or item.get("severity")),
            "timestamp": sanitize_text(item.get("timestamp"), 40),
            "source_name": sanitize_text(item.get("source_name"), 120),
            "source_url": safe_http_url(item.get("source_url")),
            "areas": [area_id for area_id in (item.get("areas") or []) if area_id],
            "lat": item.get("lat"),
            "lng": item.get("lng"),
            "layer": "unverified",
            "label": "Unverified reported event",
            "section": section,
            "condition": portal_ops.weather_condition(item) if section == "weather" else "",
            "conditions": portal_ops.weather_conditions_for(item) if section == "weather" else [],
        }
        marker = cleaned["id"] or cleaned["title"]
        if portal_ops.is_security_live_event(item):
            if marker not in seen_events:
                events.append(cleaned)
                seen_events.add(marker)
            if section == "protests" and marker not in seen_operational:
                operational.append(cleaned)
                seen_operational.add(marker)
            continue
        if section and marker not in seen_operational:
            operational.append(cleaned)
            seen_operational.add(marker)
    return {
        "ok": bool(live.get("ok")),
        "label": "Unverified reported events",
        "message": "Unverified reported events from the live OSINT feed. These are not desk findings.",
        "events": events,
        "operational": operational,
        "count": len(events),
        "last_polled_at": live.get("last_polled_at") or "",
        "last_polled_at_uk": live.get("last_polled_at_uk") or "",
        "last_checked_uk": live.get("last_checked_uk") or live.get("last_polled_at_uk") or "",
        "generated_at": live.get("generated_at") or "",
        "updated_at": live.get("updated_at") or "",
        "summaries": live.get("summaries") if isinstance(live.get("summaries"), dict) else {},
        "kept_previous": bool(live.get("kept_previous")),
        "by_area": live.get("by_area") or portal_ops.live_area_status(live),
    }


def _ensure_room_areas(areas: dict[str, Any] | None) -> dict[str, Any]:
    filled = dict(areas or {})
    for area_id in portal_ops.AREA_IDS:
        current = filled.get(area_id)
        if not isinstance(current, dict):
            current = _clean_area(area_id, {})
        else:
            current = dict(current)
            current.setdefault("id", area_id)
            current.setdefault("name", portal_ops.AREA_NAMES[area_id])
            if "tickers" not in current:
                current["tickers"] = _clean_tickers({})
            if area_id == "syria":
                current["governorates"] = _clean_governorates(current)
        default_rating = portal_ops.DEFAULT_AREA_RATINGS.get(area_id)
        if default_rating and not current.get("rating"):
            current["rating"] = default_rating
        filled[area_id] = current
    return filled


def client_area_picture(tenant: str, area_ids: list[str] | None = None) -> dict[str, Any]:
    """Area ratings for a client section without rebuilding the live feed."""
    slug = (tenant or "emerald").strip().lower() or "emerald"
    content = ensure_seeded(slug)
    snapshot = portal_store.get_ops_snapshot(slug)
    merged = _overlay_snapshot(content, snapshot)
    areas = _ensure_room_areas(merged.get("areas") if isinstance(merged.get("areas"), dict) else {})
    areas = portal_ratings.apply_areas(areas, slug)
    wanted = [area_id for area_id in (area_ids or []) if area_id]
    return {area_id: areas.get(area_id) or {} for area_id in wanted}


def room_payload(tenant: str = "emerald", *, include_picture: bool = True) -> dict[str, Any]:
    slug = (tenant or "emerald").strip().lower() or "emerald"
    content = ensure_seeded(slug)
    snapshot = portal_store.get_ops_snapshot(slug)
    merged = _overlay_snapshot(content, snapshot)
    live = _sanitize_live(portal_ops.stored_live_reported_events(limit=80))
    areas = _ensure_room_areas(merged.get("areas") if isinstance(merged.get("areas"), dict) else {})
    areas = portal_ratings.apply_areas(areas, slug)
    merged["areas"] = areas
    ticker_areas_by_item = {
        id(item): portal_ops.live_ticker_areas(item)
        for item in (live.get("operational") or [])
        if isinstance(item, dict)
    }
    ticker_now = datetime.now(timezone.utc)
    for area_id, area in areas.items():
        if not isinstance(area, dict):
            continue
        tickers = _clean_tickers(area.get("tickers"))
        desk_titles = {
            _ticker_title_key(existing.get("title"))
            for block in tickers.values()
            if isinstance(block, dict)
            for existing in (block.get("items") or [])
            if isinstance(existing, dict) and existing.get("title")
        }
        for item in live.get("operational") or []:
            if area_id not in ticker_areas_by_item.get(id(item), []):
                continue
            if not _live_ticker_item_allowed(item, area_id, desk_titles, ticker_now):
                continue
            section = item.get("section") or ""
            if section not in tickers:
                continue
            tickers[section]["items"].append(
                {
                    "title": item.get("title") or "",
                    "summary": item.get("summary") or "",
                    "source_name": item.get("source_name") or "Live report",
                    "source_url": item.get("source_url") or "",
                    "timestamp": item.get("timestamp") or "",
                    "status": "Live",
                    "condition": item.get("condition") or "",
                    "conditions": item.get("conditions") or [],
                }
            )
            tickers[section]["status"] = "Updated"
        if "weather" in tickers:
            tickers["weather"]["conditions"] = _weather_conditions(tickers["weather"].get("items") or [])
        area["tickers"] = tickers
    documents = list_showcase_documents(slug)
    now = datetime.now(timezone.utc)
    payload = {
        "ok": True,
        "tenant": slug,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_at_uk": portal_ops.format_uk(now),
        "generated_at_damascus": portal_ops.format_damascus(now),
        "as_of": merged.get("as_of") or "",
        "callout": sanitize_text(merged.get("callout"), 800),
        "areas": [{"id": area_id, "name": name} for area_id, name in portal_ops.AREAS],
        "area_data": merged.get("areas") or {},
        "assessments": merged.get("assessments") or {},
        "schedule": merged.get("schedule") or [],
        "alerts": merged.get("alerts") or [],
        "flash_alerts": merged.get("flash_alerts") or content.get("flash_alerts") or [],
        "live": live,
        "library": {
            "documents": documents,
            "clients": client_sections(documents),
            "count": len(documents),
        },
        "hormuz": hormuz_map_payload(merged, live),
        "refresh_seconds": 30,
        "demonstration": {
            "staff_tracking": {
                "label": "Example / demonstration",
                "detail": "Staff tracking is shown as a demonstration panel. No live personnel locations are connected.",
            },
            "journey_monitoring": {
                "label": "Example / demonstration",
                "detail": "Journey monitoring is shown as a demonstration panel. No live traveller positions are connected.",
            },
        },
    }
    if include_picture:
        payload["picture"] = {
            "desks": _picture_desks(snapshot, slug),
            "schedule": merged.get("schedule") or [],
            "produced": [
                {
                    "title": item.get("title"),
                    "region": item.get("region"),
                    "doc_type": item.get("doc_type_label") or item.get("doc_type"),
                    "document_date": item.get("document_date"),
                    "client": item.get("client") or "General issue",
                }
                for item in documents[:40]
            ],
        }
    return payload


HORMUZ_WINDOW_DAYS = 90
HORMUZ_CENTER = (26.55, 56.25)
HORMUZ_ZOOM = 8
HORMUZ_TOKENS = ("hormuz", "persian gulf", "arabian gulf", "gulf of oman", "strait of hormuz")


def _hormuz_text(*parts: object) -> str:
    return " ".join(str(part or "") for part in parts).lower()


def _within_hormuz_window(stamp: object, now: datetime) -> bool:
    parsed = _stamp(stamp)
    if parsed is None:
        return True
    return parsed >= now - timedelta(days=HORMUZ_WINDOW_DAYS)


def _hormuz_incident_from_pin(pin: dict[str, Any]) -> dict[str, Any] | None:
    if pin.get("lat") is None or pin.get("lng") is None:
        return None
    return {
        "id": sanitize_text(pin.get("id"), 80),
        "title": sanitize_text(pin.get("label") or pin.get("title"), 240),
        "date": sanitize_text(pin.get("timestamp") or pin.get("date"), 40),
        "location": sanitize_text(pin.get("place") or pin.get("label"), 160),
        "severity": map_rating(pin.get("rating")) or sanitize_text(pin.get("rating"), 40),
        "summary": sanitize_text(pin.get("summary") or pin.get("detail"), 400),
        "source_name": sanitize_text(pin.get("source_name"), 120),
        "source_url": safe_http_url(pin.get("source_url")),
        "lat": pin.get("lat"),
        "lng": pin.get("lng"),
        "layer": "verified",
    }


def _hormuz_incident_from_live(event: dict[str, Any]) -> dict[str, Any] | None:
    if event.get("lat") is None or event.get("lng") is None:
        return None
    haystack = _hormuz_text(event.get("title"), event.get("place"), event.get("country"), event.get("summary"))
    areas = event.get("areas") or []
    if "hormuz" not in areas and not any(token in haystack for token in HORMUZ_TOKENS):
        return None
    return {
        "id": sanitize_text(event.get("id"), 80),
        "title": sanitize_text(event.get("title"), 240),
        "date": sanitize_text(event.get("timestamp"), 40),
        "location": sanitize_text(event.get("place") or event.get("country"), 160),
        "severity": map_rating(event.get("rating")) or sanitize_text(event.get("rating"), 40),
        "summary": sanitize_text(event.get("summary"), 400),
        "source_name": sanitize_text(event.get("source_name"), 120),
        "source_url": safe_http_url(event.get("source_url")),
        "lat": event.get("lat"),
        "lng": event.get("lng"),
        "layer": "unverified",
    }


def hormuz_map_payload(content: dict[str, Any] | None = None, live: dict[str, Any] | None = None, tenant: str = "emerald") -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    if content is None or live is None:
        slug = (tenant or "emerald").strip().lower() or "emerald"
        seeded = ensure_seeded(slug)
        snapshot = portal_store.get_ops_snapshot(slug)
        content = _overlay_snapshot(seeded, snapshot)
        live = _sanitize_live(portal_ops.stored_live_reported_events(limit=80))
    incidents = []
    seen: set[str] = set()
    area = ((content or {}).get("areas") or {}).get("hormuz") or {}
    for pin in area.get("pins") or []:
        if not isinstance(pin, dict):
            continue
        if not _within_hormuz_window(pin.get("timestamp") or pin.get("date"), now):
            continue
        item = _hormuz_incident_from_pin(pin)
        if not item or not item["title"]:
            continue
        marker = item["id"] or item["title"]
        if marker in seen:
            continue
        seen.add(marker)
        incidents.append(item)
    for event in (live or {}).get("events") or []:
        if not isinstance(event, dict):
            continue
        if not _within_hormuz_window(event.get("timestamp"), now):
            continue
        item = _hormuz_incident_from_live(event)
        if not item or not item["title"]:
            continue
        marker = item["id"] or item["title"]
        if marker in seen:
            continue
        seen.add(marker)
        incidents.append(item)
    start = now - timedelta(days=HORMUZ_WINDOW_DAYS)
    return {
        "ok": True,
        "area": "hormuz",
        "name": "Strait of Hormuz",
        "center": [HORMUZ_CENTER[0], HORMUZ_CENTER[1]],
        "zoom": HORMUZ_ZOOM,
        "window_days": HORMUZ_WINDOW_DAYS,
        "from": start.strftime("%Y-%m-%d"),
        "to": now.strftime("%Y-%m-%d"),
        "count": len(incidents),
        "incidents": incidents,
    }


def admin_library_flags(tenant: str) -> list[dict[str, Any]]:
    documents = document_library.list_documents(tenant)
    hidden = portal_store.hidden_library_ids(tenant)
    rows = []
    for item in documents:
        rows.append(
            {
                "id": item["id"],
                "title": item["title"],
                "client": item.get("client") or "",
                "region": item.get("region"),
                "doc_type": item.get("doc_type"),
                "document_date": item.get("document_date"),
                "hidden": item["id"] in hidden,
                "shown": item["id"] not in hidden,
            }
        )
    return rows
