#!/usr/bin/env python3
"""Write compact governorate outline paths and bounds for the operations tiles."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "syria_governorates.geojson"
OUTPUT = ROOT / "static" / "portal" / "syria-governorates.js"

import sys

sys.path.insert(0, str(ROOT))
import syria_governorates as gov  # noqa: E402


def rings(geometry: dict) -> list[list[list[float]]]:
    kind = geometry.get("type")
    coords = geometry.get("coordinates") or []
    if kind == "Polygon":
        return [coords[0]] if coords else []
    if kind == "MultiPolygon":
        return [poly[0] for poly in coords if poly]
    return []


def bounds_for(geometry: dict) -> list[list[float]]:
    xs: list[float] = []
    ys: list[float] = []
    for ring in rings(geometry):
        for point in ring:
            xs.append(float(point[0]))
            ys.append(float(point[1]))
    return [[min(ys), min(xs)], [max(ys), max(xs)]]


def centre_for(geometry: dict) -> list[float]:
    box = bounds_for(geometry)
    return [round((box[0][0] + box[1][0]) / 2, 4), round((box[0][1] + box[1][1]) / 2, 4)]


def path_for(geometry: dict) -> str:
    sampled_rings = []
    xs: list[float] = []
    ys: list[float] = []
    for ring in rings(geometry):
        step = max(1, len(ring) // 48)
        sampled = ring[::step]
        if sampled[-1] != ring[-1]:
            sampled.append(ring[-1])
        sampled_rings.append(sampled)
        for point in sampled:
            xs.append(float(point[0]))
            ys.append(float(point[1]))
    min_lng, max_lng = min(xs), max(xs)
    min_lat, max_lat = min(ys), max(ys)
    width = max(max_lng - min_lng, 0.01)
    height = max(max_lat - min_lat, 0.01)
    pad = 10
    scale = min((160 - pad * 2) / width, (120 - pad * 2) / height)
    offset_x = (160 - width * scale) / 2
    offset_y = (120 - height * scale) / 2
    parts = []
    for sampled in sampled_rings:
        commands = []
        for index, point in enumerate(sampled):
            x = offset_x + (float(point[0]) - min_lng) * scale
            y = offset_y + (max_lat - float(point[1])) * scale
            commands.append(("M" if index == 0 else "L") + f"{x:.1f},{y:.1f}")
        commands.append("Z")
        parts.append(" ".join(commands))
    return " ".join(parts)


def main() -> None:
    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    shapes = {}
    for feature in payload.get("features") or []:
        name = ((feature.get("properties") or {}).get("name") or "").strip()
        governorate_id = gov.normalize_governorate(name)
        if not governorate_id:
            continue
        geometry = feature.get("geometry") or {}
        simplified = []
        for ring in rings(geometry):
            step = max(1, len(ring) // 40)
            sampled = [[round(float(point[0]), 4), round(float(point[1]), 4)] for point in ring[::step]]
            if sampled and sampled[-1] != [round(float(ring[-1][0]), 4), round(float(ring[-1][1]), 4)]:
                sampled.append([round(float(ring[-1][0]), 4), round(float(ring[-1][1]), 4)])
            simplified.append(sampled)
        shapes[governorate_id] = {
            "id": governorate_id,
            "name": gov.governorate_name(governorate_id),
            "path": path_for(geometry),
            "bounds": bounds_for(geometry),
            "rings": simplified,
            "centre": centre_for(geometry),
        }
    ordered = [shapes[item] for item in gov.ORDER if item in shapes]
    body = (
        "window.SYRIA_GOVERNORATES = "
        + json.dumps(ordered, separators=(",", ":"))
        + ";\n"
    )
    OUTPUT.write_text(body, encoding="utf-8")
    print(f"Wrote {OUTPUT} with {len(ordered)} governorates")


if __name__ == "__main__":
    main()
