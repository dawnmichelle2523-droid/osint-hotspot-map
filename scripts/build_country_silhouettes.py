"""Build small inline SVG silhouettes from the vendored public-domain boundaries.

Country outlines come from static/world-countries.geojson. Deir ez-Zor uses the
governorate polygon in syria_governorates.geojson. The generated file is
static/portal/country-silhouettes.js.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORLD = ROOT / "static" / "world-countries.geojson"
GOV = ROOT / "syria_governorates.geojson"
OUT = ROOT / "static" / "portal" / "country-silhouettes.js"

AREAS = {
    "syria": {"countries": ["SYR"], "focus": ["SYR"], "pad": 1.4},
    "dez": {"countries": ["SYR"], "focus": ["SYR-DY"], "pad": 0.35, "governorate": True},
    "me": {
        "countries": ["SYR", "IRQ", "LBN", "ISR", "JOR", "SAU", "YEM", "OMN", "ARE", "QAT", "KWT", "BHR", "IRN", "EGY", "TUR"],
        "focus": ["SYR", "IRQ", "LBN", "ISR", "JOR", "SAU", "YEM", "OMN", "ARE", "QAT", "KWT", "BHR", "IRN", "EGY"],
        "pad": 1.2,
    },
    "iraq": {"countries": ["IRQ"], "focus": ["IRQ"], "pad": 1.3},
    "sudan": {"countries": ["SDN"], "focus": ["SDN"], "pad": 1.5},
    "mali": {"countries": ["MLI", "CIV"], "focus": ["MLI", "CIV"], "pad": 1.1},
    "saudi": {"countries": ["SAU"], "focus": ["SAU"], "pad": 1.4},
    "cuba": {"countries": ["CUB"], "focus": ["CUB"], "pad": 0.8},
    "lebanon": {"countries": ["LBN"], "focus": ["LBN"], "pad": 0.35},
    "uganda": {"countries": ["UGA"], "focus": ["UGA"], "pad": 1.1},
    "ethiopia": {'countries': ['ETH'], 'focus': ['ETH'], 'pad': 1.1},
    "cameroon": {'countries': ['CMR'], 'focus': ['CMR'], 'pad': 1.1},
    "cotedivoire": {'countries': ['CIV'], 'focus': ['CIV'], 'pad': 1.1},
    "senegal": {'countries': ['SEN'], 'focus': ['SEN'], 'pad': 1.1},
    "madagascar": {'countries': ['MDG'], 'focus': ['MDG'], 'pad': 1.1},
    "egypt": {'countries': ['EGY'], 'focus': ['EGY'], 'pad': 1.1},
    "nigeria": {'countries': ['NGA'], 'focus': ['NGA'], 'pad': 1.1},
    "benin": {'countries': ['BEN'], 'focus': ['BEN'], 'pad': 1.1},
    "rwanda": {'countries': ['RWA'], 'focus': ['RWA'], 'pad': 0.35},
    "ukraine": {'countries': ['UKR'], 'focus': ['UKR'], 'pad': 1.1},
    "iran": {'countries': ['IRN'], 'focus': ['IRN'], 'pad': 1.1},
    "israel": {'countries': ['ISR', 'PSE'], 'focus': ['ISR', 'PSE'], 'pad': 0.35},
    "hormuz": {
        "countries": ["IRN", "OMN", "ARE"],
        "focus": ["IRN", "OMN", "ARE"],
        "pad": 0.15,
        "clip": (54.6, 25.2, 57.6, 27.6),
    },
}

NEIGHBOURS = {
    "ETH": ['ERI', 'DJI', 'SOM', 'KEN', 'SSD', 'SDN'],
    "CMR": ['NGA', 'TCD', 'CAF', 'COG', 'GAB', 'GNQ'],
    "SEN": ['MRT', 'MLI', 'GIN', 'GNB', 'GMB'],
    "MDG": [],
    "EGY": ['LBY', 'SDN', 'ISR', 'PSE', 'SAU', 'JOR'],
    "NGA": ['BEN', 'NER', 'TCD', 'CMR'],
    "BEN": ['TGO', 'BFA', 'NER', 'NGA'],
    "RWA": ['UGA', 'TZA', 'BDI', 'COD'],
    "UKR": ['POL', 'SVK', 'HUN', 'ROU', 'MDA', 'BLR', 'RUS'],
    "SYR": ["TUR", "IRQ", "JOR", "LBN", "ISR"],
    "IRQ": ["SYR", "TUR", "IRN", "KWT", "SAU", "JOR"],
    "SDN": ["SSD", "EGY", "TCD", "ETH", "ERI", "LBY", "CAF"],
    "MLI": ["DZA", "NER", "BFA", "CIV", "GIN", "SEN", "MRT"],
    "CIV": ["MLI", "BFA", "GHA", "LBR", "GIN"],
    "SAU": ["JOR", "IRQ", "KWT", "QAT", "ARE", "OMN", "YEM"],
    "CUB": [],
    "LBN": ["SYR", "ISR"],
    "UGA": ["SSD", "KEN", "TZA", "RWA", "COD"],
    "IRN": ["IRQ", "TUR", "ARM", "AZE", "TKM", "AFG", "PAK", "OMN", "ARE"],
    "ISR": ["LBN", "SYR", "JOR", "EGY"],
    "PSE": ["ISR", "JOR", "EGY"],
    "OMN": ["ARE", "SAU", "YEM", "IRN"],
    "ARE": ["SAU", "OMN", "IRN"],
}


def _rings(geometry: dict) -> list[list[list[float]]]:
    kind = geometry.get("type")
    coords = geometry.get("coordinates") or []
    if kind == "Polygon":
        return [coords[0]] if coords else []
    if kind == "MultiPolygon":
        return [poly[0] for poly in coords if poly]
    return []


def _simplify(ring: list[list[float]], step: int) -> list[list[float]]:
    if len(ring) <= 8:
        return ring
    sampled = ring[:: max(1, step)]
    if sampled[-1] != ring[-1]:
        sampled.append(ring[-1])
    return sampled


def _clip_ring(ring: list[list[float]], clip: tuple[float, float, float, float] | None) -> list[list[float]]:
    if not clip:
        return ring
    min_x, min_y, max_x, max_y = clip
    kept = []
    for lon, lat in ring:
        if min_x <= lon <= max_x and min_y <= lat <= max_y:
            kept.append([lon, lat])
        elif kept:
            kept.append([min(max(lon, min_x), max_x), min(max(lat, min_y), max_y)])
    return kept if len(kept) >= 4 else []


def _bbox(rings: list[list[list[float]]]) -> tuple[float, float, float, float]:
    xs = [pt[0] for ring in rings for pt in ring]
    ys = [pt[1] for ring in rings for pt in ring]
    return min(xs), min(ys), max(xs), max(ys)


def _path(ring: list[list[float]], bbox: tuple[float, float, float, float], width: int = 160, height: int = 120) -> str:
    min_x, min_y, max_x, max_y = bbox
    span_x = max(max_x - min_x, 0.2)
    span_y = max(max_y - min_y, 0.2)
    scale = min((width - 16) / span_x, (height - 16) / span_y)
    ox = (width - span_x * scale) / 2
    oy = (height - span_y * scale) / 2
    parts = []
    for index, (lon, lat) in enumerate(ring):
        x = ox + (lon - min_x) * scale
        y = oy + (max_y - lat) * scale
        parts.append(("M" if index == 0 else "L") + f"{x:.1f},{y:.1f}")
    return " ".join(parts) + " Z"


def _load_world() -> dict[str, dict]:
    payload = json.loads(WORLD.read_text(encoding="utf-8"))
    by_iso = {}
    for feature in payload.get("features") or []:
        iso = str((feature.get("properties") or {}).get("ISO_A3") or "").upper()
        if iso:
            by_iso[iso] = feature
    return by_iso


def _load_gov() -> dict[str, dict]:
    payload = json.loads(GOV.read_text(encoding="utf-8"))
    by_iso = {}
    for feature in payload.get("features") or []:
        iso = str((feature.get("properties") or {}).get("shapeISO") or "")
        if iso:
            by_iso[iso] = feature
    return by_iso


def build() -> dict[str, dict]:
    world = _load_world()
    gov = _load_gov()
    silhouettes = {}
    for area_id, spec in AREAS.items():
        focus_rings: list[list[list[float]]] = []
        neighbour_rings: list[list[list[float]]] = []
        clip = spec.get("clip")
        if spec.get("governorate"):
            syria = world.get("SYR")
            dez = gov.get("SYR-DY")
            if syria:
                neighbour_rings.extend(_rings(syria["geometry"]))
            if dez:
                focus_rings.extend(_rings(dez["geometry"]))
        else:
            for iso in spec["focus"]:
                feature = world.get(iso)
                if not feature:
                    continue
                for ring in _rings(feature["geometry"]):
                    clipped = _clip_ring(ring, clip)
                    if clipped:
                        focus_rings.append(clipped)
            neighbour_iso = []
            for iso in spec["countries"]:
                neighbour_iso.extend(NEIGHBOURS.get(iso) or [])
            for iso in neighbour_iso:
                if iso in spec["focus"]:
                    continue
                feature = world.get(iso)
                if not feature:
                    continue
                for ring in _rings(feature["geometry"]):
                    clipped = _clip_ring(ring, clip)
                    if clipped:
                        neighbour_rings.append(clipped)
        if not focus_rings:
            continue
        box_rings = focus_rings + neighbour_rings
        min_x, min_y, max_x, max_y = _bbox(focus_rings if spec.get("governorate") or clip else box_rings)
        pad = float(spec.get("pad") or 1.0)
        bbox = (min_x - pad, min_y - pad, max_x + pad, max_y + pad)
        step = 2 if area_id in {"me", "mali"} else 1
        silhouettes[area_id] = {
            "focus": [_path(_simplify(ring, step), bbox) for ring in focus_rings],
            "neighbours": [_path(_simplify(ring, max(step, 2)), bbox) for ring in neighbour_rings[:12]],
        }
    return silhouettes


def main() -> None:
    data = build()
    OUT.write_text(
        "window.EMERALD_SILHOUETTES = " + json.dumps(data, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes) for {', '.join(data)}")


if __name__ == "__main__":
    main()
