"""Saudi Arabia administrative region names, aliases, and document matching.

Used by the standalone /ksa site. Matching never invents a rating or incident.
The same helpers can later serve another country's subdivisions.
"""

from __future__ import annotations

import re
from typing import Any

REGIONS: tuple[dict[str, Any], ...] = (
    {"id": "riyadh", "name": "Riyadh", "aliases": ("riyadh", "ar riyad", "ar-riyad", "riyadh region")},
    {"id": "makkah", "name": "Makkah", "aliases": ("makkah", "mecca", "makkah region", "makkah al mukarramah")},
    {"id": "madinah", "name": "Madinah", "aliases": ("madinah", "medina", "al madinah", "al-madinah", "madinah region")},
    {"id": "qassim", "name": "Qassim", "aliases": ("qassim", "al qassim", "al-qassim", "qasim", "al-qassim region")},
    {
        "id": "eastern-province",
        "name": "Eastern Province",
        "aliases": ("eastern province", "eastern region", "ash sharqiyah", "ash-sharqiyah", "sharqiyah"),
    },
    {"id": "asir", "name": "Asir", "aliases": ("asir", "aseer", "'asir", "asir region")},
    {"id": "tabuk", "name": "Tabuk", "aliases": ("tabuk", "tabuk region")},
    {"id": "hail", "name": "Hail", "aliases": ("hail", "ha'il", "hayel", "hayel region", "hail region")},
    {
        "id": "northern-borders",
        "name": "Northern Borders",
        "aliases": ("northern borders", "northern borders region", "al hudud ash shamaliyah", "hudud ash shamaliyah"),
    },
    {"id": "jazan", "name": "Jazan", "aliases": ("jazan", "jizan", "gizan", "jazan region")},
    {"id": "najran", "name": "Najran", "aliases": ("najran", "najran region")},
    {"id": "al-bahah", "name": "Al Bahah", "aliases": ("al bahah", "al-bahah", "baha", "al baha", "al bahah region")},
    {"id": "al-jawf", "name": "Al Jawf", "aliases": ("al jawf", "al-jawf", "jouf", "al jouf", "al jawf region")},
)

BY_ID = {item["id"]: item for item in REGIONS}
ORDER = tuple(item["id"] for item in REGIONS)

_ALIAS_ROWS: list[tuple[str, str]] = []
for _item in REGIONS:
    for _alias in (_item["name"], _item["id"], *(_item["aliases"])):
        _ALIAS_ROWS.append((_alias.lower(), _item["id"]))
_ALIAS_ROWS.sort(key=lambda row: len(row[0]), reverse=True)

_REPORT_WORDS = {"daily", "flash", "weekly", "monthly", "brief", "briefs", "report", "reports", "assessment"}


def _fold(value: object) -> str:
    text = str(value or "").strip().lower().replace("’", "'").replace("`", "'")
    return re.sub(r"\s+", " ", text)


def normalize_region(value: object) -> str:
    text = _fold(value)
    if not text:
        return ""
    slug = text.replace("_", "-")
    if slug in BY_ID:
        return slug
    for alias, region_id in _ALIAS_ROWS:
        if text == alias or slug == alias.replace(" ", "-"):
            return region_id
    return ""


def region_name(region_id: str) -> str:
    item = BY_ID.get(region_id)
    return item["name"] if item else ""


def match_region_in_text(value: object) -> str:
    haystack = _fold(value)
    if not haystack:
        return ""
    padded = f" {haystack} "
    for alias, region_id in _ALIAS_ROWS:
        needle = alias.replace("-", " ")
        if f" {needle} " in padded or f" {alias} " in padded:
            return region_id
        if needle in haystack and len(needle) >= 5:
            return region_id
    return ""


def _alias_spans(haystack: str, alias: str) -> list[tuple[int, int]]:
    forms = {alias, alias.replace("-", " ")}
    spans = []
    for form in forms:
        start = 0
        while form and start <= len(haystack) - len(form):
            index = haystack.find(form, start)
            if index < 0:
                break
            end = index + len(form)
            before_ok = index == 0 or not haystack[index - 1].isalnum()
            after_ok = end == len(haystack) or not haystack[end].isalnum()
            if before_ok and after_ok:
                spans.append((index, end))
            start = index + 1
    return spans


def title_routes_to_region(value: object) -> str:
    haystack = _fold(value)
    if not haystack:
        return ""
    for alias, region_id in _ALIAS_ROWS:
        for index, end in _alias_spans(haystack, alias):
            rest = haystack[end:].lstrip(" -")
            first = rest.split(" ", 1)[0] if rest else ""
            if first in _REPORT_WORDS:
                return region_id
            if index == 0 and first in _REPORT_WORDS:
                return region_id
    return ""


def document_region(document: dict[str, Any] | None) -> str:
    item = document if isinstance(document, dict) else {}
    tagged = normalize_region(item.get("governorate") or item.get("region_id") or item.get("subdivision"))
    if tagged:
        return tagged
    region = _fold(item.get("region"))
    matched_region = normalize_region(region)
    if matched_region:
        return matched_region
    if region in {"saudi arabia", "saudi", "ksa", "kingdom of saudi arabia"}:
        return title_routes_to_region(item.get("title") or item.get("filename"))
    return ""


def catalogue() -> list[dict[str, str]]:
    return [{"id": item["id"], "name": item["name"]} for item in REGIONS]
