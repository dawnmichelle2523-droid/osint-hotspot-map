"""Syria governorate names, aliases, and document matching.

Used by the library, operations-room ingest, and tests. Matching never invents
a rating or incident count.
"""

from __future__ import annotations

import re
from typing import Any

GOVERNORATES: tuple[dict[str, Any], ...] = (
    {"id": "damascus", "name": "Damascus", "aliases": ("damascus",)},
    {"id": "rif-dimashq", "name": "Rif Dimashq", "aliases": ("rif dimashq", "rif-dimashq", "rural damascus")},
    {"id": "aleppo", "name": "Aleppo", "aliases": ("aleppo",)},
    {"id": "idlib", "name": "Idlib", "aliases": ("idlib", "idleb")},
    {"id": "latakia", "name": "Latakia", "aliases": ("latakia", "lattakia")},
    {"id": "tartus", "name": "Tartus", "aliases": ("tartus", "tartous")},
    {"id": "hama", "name": "Hama", "aliases": ("hama",)},
    {"id": "homs", "name": "Homs", "aliases": ("homs",)},
    {"id": "raqqa", "name": "Raqqa", "aliases": ("raqqa", "ar-raqqa", "ar raqqa")},
    {
        "id": "deir-ez-zor",
        "name": "Deir ez-Zor",
        "aliases": ("deir ez-zor", "deir ezzor", "deir ez zor", "deir-ez-zor", "deirez-zor", "dez"),
    },
    {"id": "al-hasakah", "name": "Al-Hasakah", "aliases": ("al-hasakah", "al hasakah", "al-hasakeh", "hasakah", "hasakeh", "hassakeh")},
    {"id": "daraa", "name": "Daraa", "aliases": ("daraa", "dar'a", "dara")},
    {"id": "quneitra", "name": "Quneitra", "aliases": ("quneitra",)},
    {"id": "as-suwayda", "name": "As-Suwayda", "aliases": ("as-suwayda", "as suwayda", "as-sweida", "sweida", "suwayda", "suweida")},
)

BY_ID = {item["id"]: item for item in GOVERNORATES}
ORDER = tuple(item["id"] for item in GOVERNORATES)
DEZ_ID = "deir-ez-zor"

_ALIAS_ROWS: list[tuple[str, str]] = []
for _item in GOVERNORATES:
    for _alias in (_item["name"], _item["id"], *(_item["aliases"])):
        _ALIAS_ROWS.append((_alias.lower(), _item["id"]))
_ALIAS_ROWS.sort(key=lambda row: len(row[0]), reverse=True)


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


_REPORT_WORDS = {"daily", "flash", "weekly", "monthly", "brief", "briefs", "report", "reports", "assessment"}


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
    """Route a title only when it names a governorate report, not a passing mention."""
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
    tagged = normalize_governorate(item.get("governorate"))
    if tagged:
        return tagged
    region = _fold(item.get("region"))
    if region == "syria":
        matched = title_routes_to_governorate(item.get("title"))
        if matched and matched != DEZ_ID:
            return matched
        return ""
    if region in {"deir ez-zor", "dez"}:
        return DEZ_ID
    return ""


def is_governorate_document(document: dict[str, Any] | None) -> bool:
    item = document if isinstance(document, dict) else {}
    return bool(normalize_governorate(item.get("governorate")) or match_governorate_in_text(item.get("title")))


def catalogue() -> list[dict[str, str]]:
    return [{"id": item["id"], "name": item["name"]} for item in GOVERNORATES]
