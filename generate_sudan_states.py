#!/usr/bin/env python3
"""Write sudan_states.geojson from geoBoundaries Sudan ADM1 state polygons.

Abyei is present in the source file and is omitted. It is not one of Sudan's
18 states, and this site does not draw contested control lines.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "sudan_states.geojson"
SOURCE_URL = (
    "https://github.com/wmgeolab/geoBoundaries/raw/main/"
    "releaseData/gbOpen/SDN/ADM1/geoBoundaries-SDN-ADM1_simplified.geojson"
)

sys.path.insert(0, str(ROOT))
import sudan_states as states  # noqa: E402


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
    skipped = []
    for feature in payload.get("features") or []:
        geometry = feature.get("geometry") or {}
        lengths = ring_lengths(geometry)
        if not lengths or max(lengths) < 8:
            return None
        raw = str((feature.get("properties") or {}).get("shapeName") or "")
        if raw.strip().lower().startswith("abyei"):
            skipped.append(raw)
            continue
        state_id = states.normalize_state(raw)
        if not state_id or state_id in by_id:
            print(f"Unmatched state name: {raw}")
            return None
        name = states.state_name(state_id)
        by_id[state_id] = {
            "type": "Feature",
            "properties": {
                "shapeName": name,
                "name": name,
                "id": state_id,
                "group": states.BY_ID[state_id]["group"],
                "source": "geoBoundaries SDN ADM1 simplified",
                "source_name": raw,
            },
            "geometry": geometry,
        }
    if set(by_id) != set(states.ORDER):
        missing = sorted(set(states.ORDER) - set(by_id))
        print("Missing states:", ", ".join(missing))
        return None
    if skipped:
        print("Omitted from the 18-state catalogue:", ", ".join(skipped))
    return {"type": "FeatureCollection", "features": [by_id[state_id] for state_id in states.ORDER]}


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
        print("No real Sudan state polygons were available.")
        sys.exit(1)
    OUTPUT.write_text(json.dumps(collection, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT.name} from {source} with {len(collection['features'])} states")


if __name__ == "__main__":
    main()
