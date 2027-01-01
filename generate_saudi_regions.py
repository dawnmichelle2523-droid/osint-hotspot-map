#!/usr/bin/env python3
"""Write saudi_regions.geojson from real geoBoundaries ADM1 polygons."""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "saudi_regions.geojson"
SOURCE_URL = (
    "https://github.com/wmgeolab/geoBoundaries/raw/main/"
    "releaseData/gbOpen/SAU/ADM1/geoBoundaries-SAU-ADM1_simplified.geojson"
)

NAME_MAP = {
    "Riyadh Region": "Riyadh",
    "Riyadh": "Riyadh",
    "Makkah Region": "Makkah",
    "Makkah": "Makkah",
    "Al Madinah Region": "Madinah",
    "Madinah": "Madinah",
    "Al-Qassim Region": "Qassim",
    "Qassim": "Qassim",
    "Eastern Region": "Eastern Province",
    "Eastern Province": "Eastern Province",
    "'Asir Region": "Asir",
    "Asir Region": "Asir",
    "Asir": "Asir",
    "Tabuk Region": "Tabuk",
    "Tabuk": "Tabuk",
    "Hayel Region": "Hail",
    "Hail Region": "Hail",
    "Hail": "Hail",
    "Northern Borders Region": "Northern Borders",
    "Northern Borders": "Northern Borders",
    "Jazan Region": "Jazan",
    "Jazan": "Jazan",
    "Najran Region": "Najran",
    "Najran": "Najran",
    "Al Bahah Region": "Al Bahah",
    "Al Bahah": "Al Bahah",
    "Al Jawf Region": "Al Jawf",
    "Al Jawf": "Al Jawf",
}

ORDER = [
    "Riyadh",
    "Makkah",
    "Madinah",
    "Qassim",
    "Eastern Province",
    "Asir",
    "Tabuk",
    "Hail",
    "Northern Borders",
    "Jazan",
    "Najran",
    "Al Bahah",
    "Al Jawf",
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


def canonical_name(properties: dict) -> str | None:
    raw = properties.get("shapeName") or properties.get("name") or ""
    return NAME_MAP.get(str(raw))


def normalize(payload: dict) -> dict | None:
    if payload.get("type") != "FeatureCollection" or not isinstance(payload.get("features"), list):
        return None
    by_name: dict[str, dict] = {}
    for feature in payload["features"]:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            continue
        geometry = feature.get("geometry") or {}
        if not is_real_boundary(geometry):
            return None
        properties = dict(feature.get("properties") or {})
        name = canonical_name(properties)
        if not name or name in by_name:
            return None
        properties["shapeName"] = name
        properties["name"] = name
        by_name[name] = {
            "type": "Feature",
            "properties": properties,
            "geometry": geometry,
        }
    if set(by_name) != set(ORDER):
        return None
    return {"type": "FeatureCollection", "features": [by_name[name] for name in ORDER]}


def parse_collection(raw: bytes) -> dict | None:
    if not raw or raw.lstrip().startswith(b"version https://git-lfs"):
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    return normalize(payload)


def download() -> bytes | None:
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "osint-map"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read()
    except Exception as exc:
        print(f"Download failed: {exc}")
        return None


def main() -> None:
    downloaded = download()
    collection = parse_collection(downloaded) if downloaded else None
    source = "fresh download"
    if collection is None and OUTPUT.exists():
        collection = parse_collection(OUTPUT.read_bytes())
        source = "existing real boundaries"
    if collection is None:
        print("No real Saudi region polygons were available. saudi_regions.geojson was not replaced.")
        sys.exit(1)
    OUTPUT.write_text(json.dumps(collection, ensure_ascii=False) + "\n", encoding="utf-8")
    names = [feature["properties"]["shapeName"] for feature in collection["features"]]
    print(f"Wrote {OUTPUT.name} from {source}: {', '.join(names)}")


if __name__ == "__main__":
    main()
