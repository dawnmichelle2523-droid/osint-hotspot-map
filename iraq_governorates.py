"""Iraq governorate names, aliases, and document matching.

Used by the standalone /iraq site. Matching never invents a rating or incident.
The 18 federal governorates follow the published ADM1 list. Halabja is included
because the Kurdistan Region recognises it as a governorate.
"""

from __future__ import annotations

import re
from typing import Any

GOVERNORATES: tuple[dict[str, Any], ...] = (
    {"id": "baghdad", "name": "Baghdad", "group": "federal", "aliases": ("baghdad", "baghdad governorate")},
    {"id": "basra", "name": "Basra", "group": "federal", "aliases": ("basra", "basrah", "al basrah", "al-basrah", "basra governorate")},
    {"id": "nineveh", "name": "Nineveh", "group": "federal", "aliases": ("nineveh", "ninewa", "ninawa", "mosul", "nineveh governorate")},
    {"id": "erbil", "name": "Erbil", "group": "kurdistan", "aliases": ("erbil", "irbil", "hawler", "arbil", "erbil governorate")},
    {
        "id": "sulaymaniyah",
        "name": "Sulaymaniyah",
        "group": "kurdistan",
        "aliases": ("sulaymaniyah", "sulaimaniyah", "al sulaimaniyah", "al-sulaimaniyah", "slemani", "sulaymaniyah governorate"),
    },
    {"id": "duhok", "name": "Duhok", "group": "kurdistan", "aliases": ("duhok", "dohuk", "dahuk", "dihok", "duhok governorate")},
    {"id": "kirkuk", "name": "Kirkuk", "group": "federal", "aliases": ("kirkuk", "kirkuk governorate", "tamim", "at tamim")},
    {"id": "anbar", "name": "Anbar", "group": "federal", "aliases": ("anbar", "al anbar", "al-anbar", "anbar governorate")},
    {"id": "diyala", "name": "Diyala", "group": "federal", "aliases": ("diyala", "diyala governorate")},
    {
        "id": "salah-ad-din",
        "name": "Salah ad-Din",
        "group": "federal",
        "aliases": ("salah ad din", "salah al din", "salahuddin", "salah al-din", "salah ad-din", "salah ad din governorate"),
    },
    {"id": "babil", "name": "Babil", "group": "federal", "aliases": ("babil", "babylon", "babel", "babil governorate")},
    {"id": "karbala", "name": "Karbala", "group": "federal", "aliases": ("karbala", "kerbala", "karbala governorate")},
    {"id": "najaf", "name": "Najaf", "group": "federal", "aliases": ("najaf", "an najaf", "an-najaf", "najaf governorate")},
    {"id": "wasit", "name": "Wasit", "group": "federal", "aliases": ("wasit", "wassit", "wasit governorate")},
    {
        "id": "qadisiyyah",
        "name": "Qadisiyyah",
        "group": "federal",
        "aliases": ("qadisiyyah", "qadisiyah", "al qadisiyah", "al-qadisiyah", "diwaniyah", "qadisiyyah governorate"),
    },
    {"id": "maysan", "name": "Maysan", "group": "federal", "aliases": ("maysan", "missan", "maysan governorate")},
    {"id": "dhi-qar", "name": "Dhi Qar", "group": "federal", "aliases": ("dhi qar", "dhi-qar", "thi qar", "thiqar", "dhi qar governorate")},
    {"id": "muthanna", "name": "Muthanna", "group": "federal", "aliases": ("muthanna", "al muthanna", "al-muthanna", "muthanna governorate")},
    {
        "id": "halabja",
        "name": "Halabja",
        "group": "kurdistan",
        "aliases": ("halabja", "halabcha", "halabjah", "helebce", "halabja governorate"),
    },
)

BY_ID = {item["id"]: item for item in GOVERNORATES}
ORDER = tuple(item["id"] for item in GOVERNORATES)
KURDISTAN_IDS = tuple(item["id"] for item in GOVERNORATES if item["group"] == "kurdistan")
FEDERAL_IDS = tuple(item["id"] for item in GOVERNORATES if item["group"] == "federal")

_ALIAS_ROWS: list[tuple[str, str]] = []
for _item in GOVERNORATES:
    for _alias in (_item["name"], _item["id"], *(_item["aliases"])):
        _ALIAS_ROWS.append((_alias.lower(), _item["id"]))
_ALIAS_ROWS.sort(key=lambda row: len(row[0]), reverse=True)

_REPORT_WORDS = {"daily", "flash", "weekly", "monthly", "brief", "briefs", "report", "reports", "assessment"}


def _fold(value: object) -> str:
    text = str(value or "").strip().lower().replace("’", "'").replace("`", "'")
    return re.sub(r"\s+", " ", text)


def normalize_governorate(value: object) -> str:
    text = _fold(value)
    if not text:
        return ""
    slug = text.replace("_", "-")
    if slug in BY_ID:
        return slug
    for alias, governorate_id in _ALIAS_ROWS:
        if text == alias or slug == alias.replace(" ", "-"):
            return governorate_id
    return ""


def governorate_name(governorate_id: str) -> str:
    item = BY_ID.get(governorate_id)
    return item["name"] if item else ""


def match_governorate_in_text(value: object) -> str:
    haystack = _fold(value)
    if not haystack:
        return ""
    padded = f" {haystack} "
    for alias, governorate_id in _ALIAS_ROWS:
        needle = alias.replace("-", " ")
        if f" {needle} " in padded or f" {alias} " in padded:
            return governorate_id
        if needle in haystack and len(needle) >= 5:
            return governorate_id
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


def title_routes_to_governorate(value: object) -> str:
    haystack = _fold(value)
    if not haystack:
        return ""
    for alias, governorate_id in _ALIAS_ROWS:
        for index, end in _alias_spans(haystack, alias):
            rest = haystack[end:].lstrip(" -")
            first = rest.split(" ", 1)[0] if rest else ""
            if first in _REPORT_WORDS:
                return governorate_id
            if index == 0 and first in _REPORT_WORDS:
                return governorate_id
    return ""


def document_governorate(document: dict[str, Any] | None) -> str:
    item = document if isinstance(document, dict) else {}
    tagged = normalize_governorate(item.get("governorate") or item.get("region_id") or item.get("subdivision"))
    if tagged:
        return tagged
    region = _fold(item.get("region"))
    matched_region = normalize_governorate(region)
    if matched_region:
        return matched_region
    if region in {"iraq", "republic of iraq"}:
        return title_routes_to_governorate(item.get("title") or item.get("filename"))
    return ""


def catalogue() -> list[dict[str, str]]:
    return [{"id": item["id"], "name": item["name"], "group": item["group"]} for item in GOVERNORATES]
