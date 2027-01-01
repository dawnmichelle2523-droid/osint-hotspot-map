#!/usr/bin/env python3
"""Write detailed Iraq governorate tile maps for the /iraq site.

Each tile uses the same dark governorate-tile frame as Syria and Saudi Arabia,
with a higher detail outline, neighbouring outlines for context, and a
projection so existing incident coordinates can be drawn. Ratings and
incidents are never invented here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "iraq_governorates.geojson"
WORLD = ROOT / "static" / "world-countries.geojson"
OUTPUT = ROOT / "static" / "portal" / "iraq-governorates.js"

sys.path.insert(0, str(ROOT))
import iraq_governorates as governorates  # noqa: E402

NEIGHBOUR_COUNTRIES = ("TUR", "SYR", "JOR", "SAU", "KWT", "IRN")
VIEW_PAD = 8.0
CONTEXT_RATIO = 0.16


def rings(geometry: dict) -> list[list[list[float]]]:
    kind = geometry.get("type")
    coords = geometry.get("coordinates") or []
    if kind == "Polygon":
        return [coords[0]] if coords else []
    if kind == "MultiPolygon":
        return [poly[0] for poly in coords if poly]
    return []


def ring_area(ring: list[list[float]]) -> float:
    if len(ring) < 3:
        return 0.0
    total = 0.0
    for index, point in enumerate(ring):
        nxt = ring[(index + 1) % len(ring)]
        total += float(point[0]) * float(nxt[1]) - float(nxt[0]) * float(point[1])
    return abs(total) / 2.0


def bounds_for_rings(shape_rings: list[list[list[float]]]) -> list[list[float]]:
    xs: list[float] = []
    ys: list[float] = []
    for ring in shape_rings:
        for point in ring:
            xs.append(float(point[0]))
            ys.append(float(point[1]))
    return [[min(ys), min(xs)], [max(ys), max(xs)]]


def centre_for(box: list[list[float]]) -> list[float]:
    return [round((box[0][0] + box[1][0]) / 2, 4), round((box[0][1] + box[1][1]) / 2, 4)]


def perpendicular_distance(point: list[float], start: list[float], end: list[float]) -> float:
    x, y = float(point[0]), float(point[1])
    x1, y1 = float(start[0]), float(start[1])
    x2, y2 = float(end[0]), float(end[1])
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
    proj_x, proj_y = x1 + t * dx, y1 + t * dy
    return ((x - proj_x) ** 2 + (y - proj_y) ** 2) ** 0.5


def douglas_peucker(ring: list[list[float]], tolerance: float) -> list[list[float]]:
    if len(ring) <= 4:
        return ring
    closed = ring[0] == ring[-1]
    points = ring[:-1] if closed else ring[:]
    if len(points) <= 3:
        return ring

    def simplify(section: list[list[float]]) -> list[list[float]]:
        if len(section) <= 2:
            return section
        start, end = section[0], section[-1]
        farthest = 0.0
        index = 0
        for offset, point in enumerate(section[1:-1], start=1):
            distance = perpendicular_distance(point, start, end)
            if distance > farthest:
                farthest = distance
                index = offset
        if farthest <= tolerance:
            return [start, end]
        left = simplify(section[: index + 1])
        right = simplify(section[index:])
        return left[:-1] + right

    simplified = simplify(points + [points[0]])
    if simplified[0] != simplified[-1]:
        simplified.append(simplified[0])
    return simplified if len(simplified) >= 4 else ring


def simplify_ring(ring: list[list[float]], tolerance: float) -> list[list[float]]:
    cleaned = [[round(float(point[0]), 5), round(float(point[1]), 5)] for point in ring]
    simplified = douglas_peucker(cleaned, tolerance)
    if len(simplified) < 4:
        return cleaned
    return simplified


def intersects(a: list[list[float]], b: list[list[float]]) -> bool:
    return not (a[1][1] < b[0][1] or a[0][1] > b[1][1] or a[1][0] < b[0][0] or a[0][0] > b[1][0])


def expand_box(box: list[list[float]], ratio: float) -> list[list[float]]:
    min_lat, min_lng = box[0]
    max_lat, max_lng = box[1]
    pad_lat = max((max_lat - min_lat) * ratio, 0.18)
    pad_lng = max((max_lng - min_lng) * ratio, 0.18)
    return [[min_lat - pad_lat, min_lng - pad_lng], [max_lat + pad_lat, max_lng + pad_lng]]


def project_setup(box: list[list[float]]) -> dict[str, float]:
    min_lat, min_lng = box[0]
    max_lat, max_lng = box[1]
    width = max(max_lng - min_lng, 0.01)
    height = max(max_lat - min_lat, 0.01)
    scale = min((160 - VIEW_PAD * 2) / width, (120 - VIEW_PAD * 2) / height)
    offset_x = (160 - width * scale) / 2
    offset_y = (120 - height * scale) / 2
    return {
        "minLng": min_lng,
        "maxLat": max_lat,
        "scale": scale,
        "offsetX": offset_x,
        "offsetY": offset_y,
    }


def path_for_rings(shape_rings: list[list[list[float]]], view: dict[str, float]) -> str:
    parts = []
    for ring in shape_rings:
        commands = []
        for index, point in enumerate(ring):
            x = view["offsetX"] + (float(point[0]) - view["minLng"]) * view["scale"]
            y = view["offsetY"] + (view["maxLat"] - float(point[1])) * view["scale"]
            commands.append(("M" if index == 0 else "L") + f"{x:.1f},{y:.1f}")
        commands.append("Z")
        parts.append(" ".join(commands))
    return " ".join(parts)


def sample_rings(raw_rings: list[list[list[float]]]) -> list[list[list[float]]]:
    hit_rings = []
    for ring in raw_rings:
        step = max(1, len(ring) // 80)
        sampled = [[round(float(point[0]), 4), round(float(point[1]), 4)] for point in ring[::step]]
        if sampled and sampled[-1] != [round(float(ring[-1][0]), 4), round(float(ring[-1][1]), 4)]:
            sampled.append([round(float(ring[-1][0]), 4), round(float(ring[-1][1]), 4)])
        hit_rings.append(sampled)
    return hit_rings


def load_world_neighbours() -> list[dict]:
    payload = json.loads(WORLD.read_text(encoding="utf-8"))
    rows = []
    for feature in payload.get("features") or []:
        iso = str((feature.get("properties") or {}).get("ISO_A3") or "")
        if iso not in NEIGHBOUR_COUNTRIES:
            continue
        shape_rings = rings(feature.get("geometry") or {})
        if not shape_rings:
            continue
        rows.append({"id": iso, "rings": shape_rings, "bounds": bounds_for_rings(shape_rings)})
    return rows


def main() -> None:
    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    world = load_world_neighbours()
    prepared = {}
    for feature in payload.get("features") or []:
        name = ((feature.get("properties") or {}).get("name") or "").strip()
        governorate_id = governorates.normalize_governorate(name)
        if not governorate_id:
            continue
        raw_rings = rings(feature.get("geometry") or {})
        raw_rings = sorted(raw_rings, key=ring_area, reverse=True)
        prepared[governorate_id] = {
            "id": governorate_id,
            "name": governorates.governorate_name(governorate_id),
            "group": governorates.BY_ID[governorate_id]["group"],
            "raw_rings": raw_rings,
            "bounds": bounds_for_rings(raw_rings),
        }

    shapes = []
    halabja_rings = prepared["halabja"]["raw_rings"]
    for governorate_id in governorates.ORDER:
        item = prepared[governorate_id]
        view_box = expand_box(item["bounds"], CONTEXT_RATIO)
        view = project_setup(view_box)
        focus_rings = []
        for ring in item["raw_rings"]:
            tolerance = 0.012 if ring_area(ring) > 0.4 else 0.004
            focus_rings.append(simplify_ring(ring, tolerance))
        neighbour_paths = []
        for other_id, other in prepared.items():
            if other_id == governorate_id or not intersects(view_box, other["bounds"]):
                continue
            other_rings = [simplify_ring(ring, 0.02) for ring in other["raw_rings"] if ring_area(ring) > 0.02]
            if other_rings:
                neighbour_paths.append(path_for_rings(other_rings, view))
        for country in world:
            if not intersects(view_box, country["bounds"]):
                continue
            country_rings = [simplify_ring(ring, 0.04) for ring in country["rings"] if ring_area(ring) > 0.05]
            if country_rings:
                neighbour_paths.append(path_for_rings(country_rings, view))
        shape = {
            "id": governorate_id,
            "name": item["name"],
            "group": item["group"],
            "path": path_for_rings(focus_rings, view),
            "neighbours": neighbour_paths,
            "view": {
                "minLng": round(view["minLng"], 5),
                "maxLat": round(view["maxLat"], 5),
                "scale": round(view["scale"], 5),
                "offsetX": round(view["offsetX"], 3),
                "offsetY": round(view["offsetY"], 3),
            },
            "bounds": item["bounds"],
            "rings": sample_rings(item["raw_rings"]),
            "centre": centre_for(item["bounds"]),
        }
        if governorate_id == "sulaymaniyah":
            # Federal ADM1 still draws Halabja inside Sulaymaniyah. Incident
            # matching uses the Halabja polygon so a point is not counted twice.
            shape["exclude_rings"] = sample_rings(halabja_rings)
        shapes.append(shape)

    OUTPUT.write_text("window.IRAQ_GOVERNORATES = " + json.dumps(shapes, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"Wrote {OUTPUT} with {len(shapes)} governorates")


if __name__ == "__main__":
    main()
