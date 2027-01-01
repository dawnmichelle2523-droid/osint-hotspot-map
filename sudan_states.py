"""Sudan state names, region groups, and document matching.

Used by the standalone /sudan site. Matching never invents a rating or incident.
The 18 states stay inside their administrative boundaries. Abyei is not one of
those states and is not drawn as a control line.
"""

from __future__ import annotations

import re
from typing import Any

STATES: tuple[dict[str, Any], ...] = (
    {"id": "khartoum", "name": "Khartoum", "group": "khartoum", "aliases": ("khartoum", "khartum", "al khartoum")},
    {"id": "al-jazirah", "name": "Al Jazirah", "group": "central", "aliases": ("al jazirah", "al jazira", "gezira", "al gezira", "el gezira", "jazirah")},
    {"id": "white-nile", "name": "White Nile", "group": "central", "aliases": ("white nile", "an nil al abyad", "nile white")},
    {"id": "sennar", "name": "Sennar", "group": "central", "aliases": ("sennar", "sinnar")},
    {"id": "blue-nile", "name": "Blue Nile", "group": "central", "aliases": ("blue nile", "an nil al azraq")},
    {"id": "river-nile", "name": "River Nile", "group": "northern", "aliases": ("river nile", "nahr an nil", "nile river")},
    {"id": "northern", "name": "Northern", "group": "northern", "aliases": ("northern", "northern state", "ash shamaliyah", "shamaliyah")},
    {"id": "red-sea", "name": "Red Sea", "group": "eastern", "aliases": ("red sea", "al bahr al ahmar", "bahr al ahmar")},
    {"id": "kassala", "name": "Kassala", "group": "eastern", "aliases": ("kassala", "kasala")},
    {"id": "al-qadarif", "name": "Al Qadarif", "group": "eastern", "aliases": ("al qadarif", "gedaref", "gadarif", "al gedaref", "qadarif")},
    {"id": "north-kordofan", "name": "North Kordofan", "group": "kordofan", "aliases": ("north kordofan", "north kurdufan", "shamal kurdufan")},
    {"id": "south-kordofan", "name": "South Kordofan", "group": "kordofan", "aliases": ("south kordofan", "south kurdufan", "janub kurdufan")},
    {"id": "west-kordofan", "name": "West Kordofan", "group": "kordofan", "aliases": ("west kordofan", "west kurdufan", "gharb kurdufan")},
    {"id": "north-darfur", "name": "North Darfur", "group": "darfur", "aliases": ("north darfur", "shamal darfur")},
    {"id": "south-darfur", "name": "South Darfur", "group": "darfur", "aliases": ("south darfur", "janub darfur")},
    {"id": "west-darfur", "name": "West Darfur", "group": "darfur", "aliases": ("west darfur", "gharb darfur")},
    {"id": "central-darfur", "name": "Central Darfur", "group": "darfur", "aliases": ("central darfur", "wasat darfur")},
    {"id": "east-darfur", "name": "East Darfur", "group": "darfur", "aliases": ("east darfur", "sharq darfur")},
)

GROUPS: tuple[dict[str, str], ...] = (
    {"id": "khartoum", "name": "Khartoum"},
    {"id": "central", "name": "Central"},
    {"id": "eastern", "name": "Eastern"},
    {"id": "northern", "name": "Northern"},
    {"id": "kordofan", "name": "Kordofan"},
    {"id": "darfur", "name": "Darfur"},
)

BY_ID = {item["id"]: item for item in STATES}
ORDER = tuple(item["id"] for item in STATES)

_ALIAS_ROWS: list[tuple[str, str]] = []
for _item in STATES:
    for _alias in (_item["name"], _item["id"], *(_item["aliases"])):
        _ALIAS_ROWS.append((_alias.lower(), _item["id"]))
_ALIAS_ROWS.sort(key=lambda row: len(row[0]), reverse=True)

_REPORT_WORDS = {"daily", "flash", "weekly", "monthly", "brief", "briefs", "report", "reports", "assessment"}


def _fold(value: object) -> str:
    text = str(value or "").strip().lower().replace("’", "'").replace("`", "'")
    return re.sub(r"\s+", " ", text)


def normalize_state(value: object) -> str:
    text = _fold(value)
    if not text:
        return ""
    slug = text.replace("_", "-").replace(" ", "-")
    if slug in BY_ID:
        return slug
    for alias, state_id in _ALIAS_ROWS:
        if text == alias or slug == alias.replace(" ", "-"):
            return state_id
    return ""


def state_name(state_id: str) -> str:
    item = BY_ID.get(state_id)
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


def title_routes_to_state(value: object) -> str:
    haystack = _fold(value)
    if not haystack:
        return ""
    for alias, state_id in _ALIAS_ROWS:
        for _index, end in _alias_spans(haystack, alias):
            rest = haystack[end:].lstrip(" -")
            first = rest.split(" ", 1)[0] if rest else ""
            if first in _REPORT_WORDS:
                return state_id
    return ""


def document_state(document: dict[str, Any] | None) -> str:
    item = document if isinstance(document, dict) else {}
    tagged = normalize_state(item.get("governorate") or item.get("state") or item.get("region_id") or item.get("subdivision"))
    if tagged:
        return tagged
    region = _fold(item.get("region"))
    matched = normalize_state(region)
    if matched:
        return matched
    if region in {"sudan", "republic of sudan"}:
        return title_routes_to_state(item.get("title") or item.get("filename"))
    return ""


def catalogue() -> list[dict[str, str]]:
    return [{"id": item["id"], "name": item["name"], "group": item["group"]} for item in STATES]


def group_ids(group_id: str) -> list[str]:
    return [item["id"] for item in STATES if item["group"] == group_id]
