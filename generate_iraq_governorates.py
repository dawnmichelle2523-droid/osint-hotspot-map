#!/usr/bin/env python3
"""Write iraq_governorates.geojson from real geoBoundaries polygons.

The 18 federal governorates come from Iraq ADM1. Halabja is not a separate
feature in that 2022 ADM1 file, so the Halabja polygon comes from the
geoBoundaries ADM2 Halabcha district published by the Iraq Central Statistics
Office and OCHA.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "iraq_governorates.geojson"
ADM1_URL = (
    "https://github.com/wmgeolab/geoBoundaries/raw/main/"
    "releaseData/gbOpen/IRQ/ADM1/geoBoundaries-IRQ-ADM1.geojson"
)
ADM2_URL = (
    "https://github.com/wmgeolab/geoBoundaries/raw/main/"
    "releaseData/gbOpen/IRQ/ADM2/geoBoundaries-IRQ-ADM2.geojson"
)

NAME_MAP = {
    "Baghdad": "Baghdad",
    "Al-Basrah": "Basra",
    "Basra": "Basra",
    "Ninawa": "Nineveh",
    "Nineveh": "Nineveh",
    "Erbil": "Erbil",
    "Al-Sulaimaniyah": "Sulaymaniyah",
    "Sulaymaniyah": "Sulaymaniyah",
    "Dohuk": "Duhok",
    "Duhok": "Duhok",
    "Kirkuk": "Kirkuk",
    "Al-Anbar": "Anbar",
    "Anbar": "Anbar",
    "Diyala": "Diyala",
    "Salah al-Din": "Salah ad-Din",
    "Salah ad-Din": "Salah ad-Din",
    "Babil": "Babil",
    "Karbala": "Karbala",
    "An-Najaf": "Najaf",
    "Najaf": "Najaf",
    "Wasit": "Wasit",
    "Al-Qadisiyah": "Qadisiyyah",
    "Qadisiyyah": "Qadisiyyah",
    "Maysan": "Maysan",
    "Dhi Qar": "Dhi Qar",
    "Al-Muthanna": "Muthanna",
    "Muthanna": "Muthanna",
}

ORDER = [
    "Baghdad",
    "Basra",
    "Nineveh",
    "Erbil",
    "Sulaymaniyah",
    "Duhok",
    "Kirkuk",
    "Anbar",
    "Diyala",
    "Salah ad-Din",
    "Babil",
    "Karbala",
    "Najaf",
    "Wasit",
    "Qadisiyyah",
    "Maysan",
    "Dhi Qar",
    "Muthanna",
    "Halabja",
]


def ring_lengths(geometry: dict) -> list[int]:
    coords = geometry.get("coordinates")
    kind = geometry.get("type")
    lengths: list[int] = []
    if kind == "Polygon" and isinstance(coords, list):
        lengths.extend(len(ring) for ring in coords if isinstance(ring, list))
    elif kind == "MultiPolygon" and isinstance(coords, list):
        for polygon in coords:
            if isinstance(polygon, list):
                lengths.extend(len(ring) for ring in polygon if isinstance(ring, list))
    return lengths


def is_real_boundary(geometry: dict) -> bool:
    lengths = ring_lengths(geometry)
    return bool(lengths) and max(lengths) >= 20


def download(url: str) -> bytes | None:
    request = urllib.request.Request(url, headers={"User-Agent": "osint-map"})
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return response.read()
    except Exception as exc:
        print(f"Download failed: {exc}")
        return None


def parse_json(raw: bytes | None) -> dict | None:
    if not raw or raw.lstrip().startswith(b"version https://git-lfs"):
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def feature_row(feature: dict, name: str, source: str) -> dict | None:
    geometry = feature.get("geometry") or {}
    if not is_real_boundary(geometry):
        return None
    properties = dict(feature.get("properties") or {})
    properties["shapeName"] = name
    properties["name"] = name
    properties["source"] = source
    return {"type": "Feature", "properties": properties, "geometry": geometry}


def normalize(adm1: dict, adm2: dict) -> dict | None:
    if adm1.get("type") != "FeatureCollection" or adm2.get("type") != "FeatureCollection":
        return None
    by_name: dict[str, dict] = {}
    for feature in adm1.get("features") or []:
        if not isinstance(feature, dict):
            return None
        raw = str((feature.get("properties") or {}).get("shapeName") or "")
        name = NAME_MAP.get(raw)
        if not name or name in by_name:
            return None
        row = feature_row(feature, name, "geoBoundaries IRQ ADM1")
        if row is None:
            return None
        by_name[name] = row
    if set(by_name) != set(ORDER) - {"Halabja"}:
        return None
    halabja = None
    for feature in adm2.get("features") or []:
        raw = str((feature.get("properties") or {}).get("shapeName") or "")
        if raw in {"Halabcha", "Halabja"}:
            halabja = feature_row(feature, "Halabja", "geoBoundaries IRQ ADM2 Halabcha")
            break
    if halabja is None:
        return None
    by_name["Halabja"] = halabja
    return {"type": "FeatureCollection", "features": [by_name[name] for name in ORDER]}


def main() -> None:
    adm1 = parse_json(download(ADM1_URL))
    adm2 = parse_json(download(ADM2_URL))
    collection = normalize(adm1, adm2) if adm1 and adm2 else None
    source = "fresh download"
    if collection is None and OUTPUT.exists():
        existing = parse_json(OUTPUT.read_bytes())
        if existing and existing.get("type") == "FeatureCollection" and len(existing.get("features") or []) == 19:
            collection = existing
            source = "existing real boundaries"
    if collection is None:
        print("No real Iraq governorate polygons were available. iraq_governorates.geojson was not replaced.")
        sys.exit(1)
    OUTPUT.write_text(json.dumps(collection, ensure_ascii=False) + "\n", encoding="utf-8")
    names = [feature["properties"]["shapeName"] for feature in collection["features"]]
    print(f"Wrote {OUTPUT.name} from {source}: {', '.join(names)}")


if __name__ == "__main__":
    main()
