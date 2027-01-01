#!/usr/bin/env python3
"""Write compact Saudi region outline paths and bounds for the /ksa tiles."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "saudi_regions.geojson"
OUTPUT = ROOT / "static" / "portal" / "saudi-regions.js"

sys.path.insert(0, str(ROOT))
import saudi_regions as regions  # noqa: E402

import importlib.util

_SPEC = importlib.util.spec_from_file_location(
    "build_governorate_silhouettes",
    Path(__file__).resolve().parent / "build_governorate_silhouettes.py",
)
_GOV = importlib.util.module_from_spec(_SPEC)
assert _SPEC and _SPEC.loader
_SPEC.loader.exec_module(_GOV)
bounds_for = _GOV.bounds_for
centre_for = _GOV.centre_for
path_for = _GOV.path_for
rings = _GOV.rings


def main() -> None:
    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    shapes = {}
    for feature in payload.get("features") or []:
        name = ((feature.get("properties") or {}).get("name") or "").strip()
        region_id = regions.normalize_region(name)
        if not region_id:
            continue
        geometry = feature.get("geometry") or {}
        simplified = []
        for ring in rings(geometry):
            step = max(1, len(ring) // 40)
            sampled = [[round(float(point[0]), 4), round(float(point[1]), 4)] for point in ring[::step]]
            if sampled and sampled[-1] != [round(float(ring[-1][0]), 4), round(float(ring[-1][1]), 4)]:
                sampled.append([round(float(ring[-1][0]), 4), round(float(ring[-1][1]), 4)])
            simplified.append(sampled)
        shapes[region_id] = {
            "id": region_id,
            "name": regions.region_name(region_id),
            "path": path_for(geometry),
            "bounds": bounds_for(geometry),
            "rings": simplified,
            "centre": centre_for(geometry),
        }
    ordered = [shapes[item] for item in regions.ORDER if item in shapes]
    body = "window.SAUDI_REGIONS = " + json.dumps(ordered, separators=(",", ":")) + ";\n"
    OUTPUT.write_text(body, encoding="utf-8")
    print(f"Wrote {OUTPUT} with {len(ordered)} regions")


if __name__ == "__main__":
    main()
