"""Kenya county names, former-province groups, and document matching.

Used by the standalone /kenya site. Matching never invents a rating or incident.
The 47 counties are grouped by the eight former provinces so the landing page
stays within three clicks.
"""

from __future__ import annotations

import re
from typing import Any

COUNTIES: tuple[dict[str, Any], ...] = (
    {"id": "nairobi", "name": "Nairobi", "group": "nairobi", "aliases": ("nairobi", "nairobi county", "nairobi city")},
    {"id": "kiambu", "name": "Kiambu", "group": "central", "aliases": ("kiambu",)},
    {"id": "kirinyaga", "name": "Kirinyaga", "group": "central", "aliases": ("kirinyaga",)},
    {"id": "muranga", "name": "Murang'a", "group": "central", "aliases": ("muranga", "murang'a", "murang’a")},
    {"id": "nyandarua", "name": "Nyandarua", "group": "central", "aliases": ("nyandarua",)},
    {"id": "nyeri", "name": "Nyeri", "group": "central", "aliases": ("nyeri",)},
    {"id": "kilifi", "name": "Kilifi", "group": "coast", "aliases": ("kilifi",)},
    {"id": "kwale", "name": "Kwale", "group": "coast", "aliases": ("kwale",)},
    {"id": "lamu", "name": "Lamu", "group": "coast", "aliases": ("lamu",)},
    {"id": "mombasa", "name": "Mombasa", "group": "coast", "aliases": ("mombasa",)},
    {"id": "taita-taveta", "name": "Taita Taveta", "group": "coast", "aliases": ("taita taveta", "taita-taveta", "taita")},
    {"id": "tana-river", "name": "Tana River", "group": "coast", "aliases": ("tana river", "tana-river")},
    {"id": "embu", "name": "Embu", "group": "eastern", "aliases": ("embu",)},
    {"id": "isiolo", "name": "Isiolo", "group": "eastern", "aliases": ("isiolo",)},
    {"id": "kitui", "name": "Kitui", "group": "eastern", "aliases": ("kitui",)},
    {"id": "machakos", "name": "Machakos", "group": "eastern", "aliases": ("machakos",)},
    {"id": "makueni", "name": "Makueni", "group": "eastern", "aliases": ("makueni",)},
    {"id": "marsabit", "name": "Marsabit", "group": "eastern", "aliases": ("marsabit",)},
    {"id": "meru", "name": "Meru", "group": "eastern", "aliases": ("meru",)},
    {"id": "tharaka-nithi", "name": "Tharaka-Nithi", "group": "eastern", "aliases": ("tharaka-nithi", "tharaka nithi", "tharaka")},
    {"id": "garissa", "name": "Garissa", "group": "north-eastern", "aliases": ("garissa",)},
    {"id": "mandera", "name": "Mandera", "group": "north-eastern", "aliases": ("mandera",)},
    {"id": "wajir", "name": "Wajir", "group": "north-eastern", "aliases": ("wajir",)},
    {"id": "homa-bay", "name": "Homa Bay", "group": "nyanza", "aliases": ("homa bay", "homa-bay", "homabay")},
    {"id": "kisii", "name": "Kisii", "group": "nyanza", "aliases": ("kisii",)},
    {"id": "kisumu", "name": "Kisumu", "group": "nyanza", "aliases": ("kisumu",)},
    {"id": "migori", "name": "Migori", "group": "nyanza", "aliases": ("migori",)},
    {"id": "nyamira", "name": "Nyamira", "group": "nyanza", "aliases": ("nyamira",)},
    {"id": "siaya", "name": "Siaya", "group": "nyanza", "aliases": ("siaya",)},
    {"id": "baringo", "name": "Baringo", "group": "rift-valley", "aliases": ("baringo",)},
    {"id": "bomet", "name": "Bomet", "group": "rift-valley", "aliases": ("bomet",)},
    {"id": "elgeyo-marakwet", "name": "Elgeyo-Marakwet", "group": "rift-valley", "aliases": ("elgeyo-marakwet", "elgeyo marakwet", "keiyo marakwet")},
    {"id": "kajiado", "name": "Kajiado", "group": "rift-valley", "aliases": ("kajiado",)},
    {"id": "kericho", "name": "Kericho", "group": "rift-valley", "aliases": ("kericho",)},
    {"id": "laikipia", "name": "Laikipia", "group": "rift-valley", "aliases": ("laikipia",)},
    {"id": "nakuru", "name": "Nakuru", "group": "rift-valley", "aliases": ("nakuru",)},
    {"id": "nandi", "name": "Nandi", "group": "rift-valley", "aliases": ("nandi",)},
    {"id": "narok", "name": "Narok", "group": "rift-valley", "aliases": ("narok",)},
    {"id": "samburu", "name": "Samburu", "group": "rift-valley", "aliases": ("samburu",)},
    {"id": "trans-nzoia", "name": "Trans Nzoia", "group": "rift-valley", "aliases": ("trans nzoia", "trans-nzoia", "transnzoia")},
    {"id": "turkana", "name": "Turkana", "group": "rift-valley", "aliases": ("turkana",)},
    {"id": "uasin-gishu", "name": "Uasin Gishu", "group": "rift-valley", "aliases": ("uasin gishu", "uasin-gishu")},
    {"id": "west-pokot", "name": "West Pokot", "group": "rift-valley", "aliases": ("west pokot", "west-pokot")},
    {"id": "bungoma", "name": "Bungoma", "group": "western", "aliases": ("bungoma",)},
    {"id": "busia", "name": "Busia", "group": "western", "aliases": ("busia",)},
    {"id": "kakamega", "name": "Kakamega", "group": "western", "aliases": ("kakamega",)},
    {"id": "vihiga", "name": "Vihiga", "group": "western", "aliases": ("vihiga",)},
)

GROUPS: tuple[dict[str, str], ...] = (
    {"id": "nairobi", "name": "Nairobi"},
    {"id": "central", "name": "Central"},
    {"id": "coast", "name": "Coast"},
    {"id": "eastern", "name": "Eastern"},
    {"id": "north-eastern", "name": "North Eastern"},
    {"id": "nyanza", "name": "Nyanza"},
    {"id": "rift-valley", "name": "Rift Valley"},
    {"id": "western", "name": "Western"},
)

BY_ID = {item["id"]: item for item in COUNTIES}
ORDER = tuple(item["id"] for item in COUNTIES)

_ALIAS_ROWS: list[tuple[str, str]] = []
for _item in COUNTIES:
    for _alias in (_item["name"], _item["id"], *(_item["aliases"])):
        _ALIAS_ROWS.append((_alias.lower().replace("'", ""), _item["id"]))
_ALIAS_ROWS.sort(key=lambda row: len(row[0]), reverse=True)

_REPORT_WORDS = {"daily", "flash", "weekly", "monthly", "brief", "briefs", "report", "reports", "assessment"}


def _fold(value: object) -> str:
    text = str(value or "").strip().lower().replace("’", "'").replace("`", "'").replace("'", "")
    return re.sub(r"\s+", " ", text)


def normalize_county(value: object) -> str:
    text = _fold(value)
    if not text:
        return ""
    slug = text.replace("_", "-").replace(" ", "-")
    if slug in BY_ID:
        return slug
    for alias, county_id in _ALIAS_ROWS:
        if text == alias or slug == alias.replace(" ", "-"):
            return county_id
    return ""


def county_name(county_id: str) -> str:
    item = BY_ID.get(county_id)
    return item["name"] if item else ""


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


def title_routes_to_county(value: object) -> str:
    haystack = _fold(value)
    if not haystack:
        return ""
    for alias, county_id in _ALIAS_ROWS:
        for _index, end in _alias_spans(haystack, alias):
            rest = haystack[end:].lstrip(" -")
            first = rest.split(" ", 1)[0] if rest else ""
            if first in _REPORT_WORDS:
                return county_id
    return ""


def document_county(document: dict[str, Any] | None) -> str:
    item = document if isinstance(document, dict) else {}
    tagged = normalize_county(item.get("governorate") or item.get("county") or item.get("region_id") or item.get("subdivision"))
    if tagged:
        return tagged
    region = _fold(item.get("region"))
    matched = normalize_county(region)
    if matched:
        return matched
    if region in {"kenya", "republic of kenya"}:
        return title_routes_to_county(item.get("title") or item.get("filename"))
    return ""


def catalogue() -> list[dict[str, str]]:
    return [{"id": item["id"], "name": item["name"], "group": item["group"]} for item in COUNTIES]


def group_ids(group_id: str) -> list[str]:
    return [item["id"] for item in COUNTIES if item["group"] == group_id]
