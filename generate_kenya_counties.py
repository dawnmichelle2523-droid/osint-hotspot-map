#!/usr/bin/env python3
"""Write kenya_counties.geojson from geoBoundaries Kenya ADM1 county polygons."""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "kenya_counties.geojson"
SOURCE_URL = (
    "https://github.com/wmgeolab/geoBoundaries/raw/main/"
    "releaseData/gbOpen/KEN/ADM1/geoBoundaries-KEN-ADM1_simplified.geojson"
)

sys.path.insert(0, str(ROOT))
import kenya_counties as counties  # noqa: E402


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


def download() -> bytes | None:
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "osint-map"})
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return response.read()
    except Exception as exc:
        print(f"Download failed: {exc}")
        return None


def normalize(payload: dict) -> dict | None:
    if payload.get("type") != "FeatureCollection":
        return None
    by_id: dict[str, dict] = {}
    for feature in payload.get("features") or []:
        geometry = feature.get("geometry") or {}
        lengths = ring_lengths(geometry)
        if not lengths or max(lengths) < 8:
            return None
        raw = str((feature.get("properties") or {}).get("shapeName") or "")
        county_id = counties.normalize_county(raw)
        if not county_id or county_id in by_id:
            print(f"Unmatched county name: {raw}")
            return None
        name = counties.county_name(county_id)
        by_id[county_id] = {
            "type": "Feature",
            "properties": {
                "shapeName": name,
                "name": name,
                "id": county_id,
                "group": counties.BY_ID[county_id]["group"],
                "source": "geoBoundaries KEN ADM1 simplified",
            },
            "geometry": geometry,
        }
    if set(by_id) != set(counties.ORDER):
        missing = sorted(set(counties.ORDER) - set(by_id))
        print("Missing counties:", ", ".join(missing))
        return None
    return {"type": "FeatureCollection", "features": [by_id[county_id] for county_id in counties.ORDER]}


def main() -> None:
    raw = download()
    collection = None
    if raw:
        try:
            collection = normalize(json.loads(raw))
        except json.JSONDecodeError:
            collection = None
    source = "fresh download"
    if collection is None and OUTPUT.exists():
        collection = normalize(json.loads(OUTPUT.read_text(encoding="utf-8")))
        source = "existing real boundaries"
    if collection is None:
        print("No real Kenya county polygons were available.")
        sys.exit(1)
    OUTPUT.write_text(json.dumps(collection, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT.name} from {source} with {len(collection['features'])} counties")


if __name__ == "__main__":
    main()
