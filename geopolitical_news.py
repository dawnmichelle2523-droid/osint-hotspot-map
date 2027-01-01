"""Site-wide geopolitical headline feed and news-report library.

Headlines come only from the existing news wires and the stored live OSINT
snapshot. Nothing is invented. Reports are library documents filed under the
Geopolitical News region.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import feed_quality
import portal_library
import portal_ops
import portal_store

LIBRARY_REGION = "Geopolitical News"
REPORT_TYPES = ("daily", "weekly", "monthly")
REGIONS = (
    "Global",
    "Middle East",
    "Africa",
    "Europe and Russia/Ukraine",
    "Asia-Pacific",
    "Americas",
)

_THEATRE_REGION = {
    "Middle East": "Middle East",
    "Africa": "Africa",
    "UK & Europe": "Europe and Russia/Ukraine",
    "Russia & Ukraine": "Europe and Russia/Ukraine",
    "APAC": "Asia-Pacific",
    "South Asia": "Asia-Pacific",
    "Australia": "Asia-Pacific",
    "Afghanistan": "Asia-Pacific",
    "United States": "Americas",
    "Canada": "Americas",
    "South America": "Americas",
}

_AMERICAS = {
    "mexico", "guatemala", "belize", "honduras", "el salvador", "nicaragua",
    "costa rica", "panama", "cuba", "haiti", "dominican republic", "jamaica",
    "trinidad and tobago", "bahamas", "barbados", "guyana", "suriname",
    "bolivia", "paraguay", "uruguay", "puerto rico",
}
_AFRICA_EXTRA = {
    "south sudan", "eritrea", "djibouti", "rwanda", "burundi", "malawi",
    "zambia", "zimbabwe", "botswana", "namibia", "lesotho", "eswatini",
    "madagascar", "mauritius", "gabon", "congo", "republic of the congo",
    "central african republic", "burkina faso", "benin", "togo", "liberia",
    "sierra leone", "guinea", "guinea-bissau", "gambia", "mauritania",
    "western sahara", "ivory coast", "cote d'ivoire", "côte d'ivoire",
}
_EUROPE_EXTRA = {
    "ukraine", "russia", "belarus", "moldova", "serbia", "croatia",
    "bosnia and herzegovina", "albania", "north macedonia", "montenegro",
    "kosovo", "slovenia", "slovakia", "bulgaria", "estonia", "latvia",
    "lithuania", "iceland", "malta", "cyprus", "georgia", "armenia",
    "azerbaijan",
}
_ASIA_EXTRA = {
    "myanmar", "burma", "cambodia", "laos", "mongolia", "north korea",
    "papua new guinea", "new zealand", "fiji", "kazakhstan", "uzbekistan",
    "turkmenistan", "kyrgyzstan", "tajikistan", "bhutan", "maldives",
    "timor-leste", "brunei",
}
_MIDDLE_EAST_EXTRA = {
    "syria", "iraq", "iran", "lebanon", "israel", "palestine", "jordan",
    "yemen", "saudi arabia", "uae", "united arab emirates", "qatar",
    "bahrain", "kuwait", "oman", "sudan",
}


def _text(value: object, limit: int = 240) -> str:
    return " ".join(str(value or "").split())[:limit]


def _background_disabled() -> bool:
    return (os.environ.get("DISABLE_BACKGROUND") or "").strip().lower() in {"1", "true", "yes"}


def region_for(country: object, fallback: object = "") -> str:
    name = _text(country, 80)
    key = name.lower()
    if key in _MIDDLE_EAST_EXTRA:
        return "Middle East"
    if key in _AFRICA_EXTRA:
        return "Africa"
    if key in _EUROPE_EXTRA:
        return "Europe and Russia/Ukraine"
    if key in _ASIA_EXTRA:
        return "Asia-Pacific"
    if key in _AMERICAS:
        return "Americas"
    theatre = feed_quality.theatre_for(name) if name else ""
    mapped = _THEATRE_REGION.get(theatre)
    if mapped:
        return mapped
    fallback_text = _text(fallback, 80)
    if fallback_text in REGIONS:
        return fallback_text
    fallback_map = {
        "middle east": "Middle East",
        "africa": "Africa",
        "south america": "Americas",
        "canada": "Americas",
        "united states": "Americas",
        "afghanistan": "Asia-Pacific",
        "apac": "Asia-Pacific",
    }
    return fallback_map.get(fallback_text.lower(), "Global")


def normalize_region_filter(value: object) -> str:
    text = _text(value, 80)
    if not text or text.lower() in {"all", "global"}:
        return "Global"
    lookup = {item.lower(): item for item in REGIONS}
    aliases = {
        "europe": "Europe and Russia/Ukraine",
        "russia/ukraine": "Europe and Russia/Ukraine",
        "russia and ukraine": "Europe and Russia/Ukraine",
        "asia pacific": "Asia-Pacific",
        "asia-pacific": "Asia-Pacific",
        "america": "Americas",
    }
    return lookup.get(text.lower()) or aliases.get(text.lower()) or "Global"


def _safe_url(value: object) -> str:
    text = _text(value, 500)
    parsed = urlparse(text)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return text
    return ""


def _uk_time(stamp: object) -> str:
    moment = portal_ops.parse_stamp(stamp)
    if moment is None:
        return ""
    return portal_ops.format_uk(moment)


_NOT_GEOPOLITICAL = re.compile(
    r"\b(nba|nfl|mlb|nhl|premier league|champions league|world cup|grand slam|"
    r"touchdown|hat-trick|hat trick|box office|celebrity|oscar|grammy|"
    r"spurs|lakers|yankees|wembanyama)\b",
    re.I,
)


def _is_geopolitical(title: str) -> bool:
    return not _NOT_GEOPOLITICAL.search(title or "")


def _title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def _news_items() -> list[dict[str, Any]]:
    import news_stream

    if not _background_disabled():
        news_stream.kick()
    with news_stream._lock:
        news_stream._load()
        rows = list(news_stream._memory.get("items") or [])
    items = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = _text(row.get("title"), 240)
        url = _safe_url(row.get("source") or row.get("source_url") or row.get("url"))
        if not title or not url or not _is_geopolitical(title):
            continue
        country = _text(row.get("country"), 80)
        items.append(
            {
                "title": title,
                "source_name": _text(row.get("source_name"), 120) or "News wire",
                "url": url,
                "timestamp": _text(row.get("timestamp"), 40),
                "country": country,
                "region": region_for(country, row.get("region")),
            }
        )
    return items


def _live_items() -> list[dict[str, Any]]:
    try:
        payload = portal_ops._stored_live_source_payload()
    except Exception:
        payload = {}
    features = portal_ops._live_features_from_payload(payload if isinstance(payload, dict) else {})
    if not features:
        try:
            features = portal_ops._stored_osint_features()
        except Exception:
            features = []
    items = []
    for feature in features:
        props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
        title = _text(props.get("title") or props.get("summary"), 240)
        url = _safe_url(portal_ops.live_source_url(props))
        if not title or not url or not _is_geopolitical(title):
            continue
        country = _text(props.get("country") or props.get("region"), 80)
        source_name = _text(
            props.get("source_name") or props.get("source_label") or props.get("source"),
            120,
        )
        if source_name.startswith("http"):
            source_name = ""
        items.append(
            {
                "title": title,
                "source_name": source_name or "Live report",
                "url": url,
                "timestamp": _text(props.get("timestamp"), 40),
                "country": country,
                "region": region_for(country, props.get("region")),
            }
        )
    return items


def collect_headlines() -> list[dict[str, Any]]:
    seen: set[str] = set()
    merged: list[dict[str, Any]] = []
    for item in _news_items() + _live_items():
        key = _title_key(item["title"])
        if not key or key in seen:
            continue
        seen.add(key)
        merged.append(item)
    merged.sort(key=lambda item: str(item.get("timestamp") or ""), reverse=True)
    return merged[:80]


def headline_payload(region: str = "", country: str = "") -> dict[str, Any]:
    wanted_region = normalize_region_filter(region)
    wanted_country = _text(country, 80)
    items = collect_headlines()
    countries = sorted({item["country"] for item in items if item.get("country")})
    if wanted_region != "Global":
        items = [item for item in items if item.get("region") == wanted_region]
    if wanted_country:
        items = [item for item in items if str(item.get("country") or "").lower() == wanted_country.lower()]
    public = []
    for item in items:
        public.append(
            {
                "title": item["title"],
                "source_name": item["source_name"],
                "url": item["url"],
                "timestamp": item.get("timestamp") or "",
                "time_uk": _uk_time(item.get("timestamp")),
                "country": item.get("country") or "",
                "region": item.get("region") or "Global",
            }
        )
    return {
        "ok": True,
        "region": wanted_region,
        "country": wanted_country,
        "regions": list(REGIONS),
        "countries": countries,
        "items": public,
        "count": len(public),
        "empty": not public,
        "generated_at_uk": portal_ops.format_uk(datetime.now(timezone.utc)),
    }


def list_reports(tenant: str, *, doc_type: str = "", month: str = "") -> list[dict[str, Any]]:
    wanted_type = portal_library.normalize_doc_type(doc_type) if doc_type else None
    if wanted_type and wanted_type not in REPORT_TYPES:
        return []
    documents = portal_library.list_documents(
        tenant,
        region=LIBRARY_REGION,
        doc_type=wanted_type,
        month=_text(month, 7) or None,
        limit=500,
    )
    documents = [
        item
        for item in documents
        if (portal_library.normalize_doc_type(item.get("doc_type")) or "") in REPORT_TYPES
    ]
    documents.sort(
        key=lambda item: (str(item.get("document_date") or ""), str(item.get("updated_at") or "")),
        reverse=True,
    )
    public = []
    for item in documents:
        document_id = item.get("id") or ""
        public.append(
            {
                "id": document_id,
                "filename": item.get("filename") or item.get("title") or "",
                "title": item.get("title") or "",
                "document_date": item.get("document_date") or "",
                "doc_type": item.get("doc_type") or "",
                "open_path": f"/geopolitical-news/library/{document_id}/file",
                "download_path": f"/geopolitical-news/library/{document_id}/file?download=1",
            }
        )
    return public


def report_document(document_id: str, tenant: str) -> dict[str, Any] | None:
    document = portal_store.get_library_document(document_id)
    if document is None or document.get("tenant") != tenant:
        return None
    region = portal_library.normalize_region(document.get("region")) or _text(document.get("region"), 80)
    doc_type = portal_library.normalize_doc_type(document.get("doc_type")) or ""
    if region != LIBRARY_REGION or doc_type not in REPORT_TYPES:
        return None
    return document
