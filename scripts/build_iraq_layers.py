#!/usr/bin/env python3
"""Build the five Iraq overlay GeoJSON layers used by /iraq and PDF brief maps.

Sources stay outside the public repo. Re-run this script after downloading:

- OCHA HDX COD-AB Iraq GeoJSON (irq_admin0/1/2)
- Natural Earth 10m admin-0 countries, for 5 km border strips
- Global Energy Monitor extraction, pipeline, and NETL facility tables
  redistributed as CC BY 4.0 / public-domain open files

The committed outputs live in data/iraq-layers/.
"""

from __future__ import annotations

import json
import math
import zipfile
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from shapely.geometry import LineString, Point, box, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
import shapely
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "iraq-layers"
CACHE = Path("/tmp/iraq-layers")

HDX_ZIP = (
    "https://data.humdata.org/dataset/488bb3cd-3ce9-49d3-862a-3ce7975c63e1/"
    "resource/25e54f4c-8776-486a-80cd-b6675fc4d53c/download/irq_admin_boundaries.geojson.zip"
)
NE_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    "master/geojson/ne_10m_admin_0_countries.geojson"
)
PIPE_URL = "https://energymap.marain.space/data/pipelines.geojson"
ASSET_URL = "https://energymap.marain.space/data/assets_open.parquet"

ADM1_NAMES = {
    "Al-Anbar": "Anbar",
    "Al-Basrah": "Basra",
    "Al-Muthanna": "Muthanna",
    "Al-Najaf": "Najaf",
    "Al-Qadissiya": "Qadisiyyah",
    "Al-Sulaymaniyah": "Sulaymaniyah",
    "Babil": "Babil",
    "Baghdad": "Baghdad",
    "Duhok": "Duhok",
    "Diyala": "Diyala",
    "Erbil": "Erbil",
    "Kerbala": "Karbala",
    "Kirkuk": "Kirkuk",
    "Maysan": "Maysan",
    "Ninewa": "Nineveh",
    "Salah Al-Din": "Salah al-Din",
    "Thi Qar": "Dhi Qar",
    "Wassit": "Wasit",
}
KURDISTAN = {"Duhok", "Erbil", "Sulaymaniyah"}
ALL_TRAVEL_GOVS = {"Nineveh", "Kirkuk", "Salah al-Din"}
ANBAR_WEST_DISTRICTS = {"Al-Kaim", "Al-Rutba", "Ana", "Haditha", "Heet"}
DISPUTED_DISTRICTS = {
    ("Kirkuk", None),
    ("Ninewa", "Sinjar"),
    ("Ninewa", "Al-Hamdaniya"),
    ("Ninewa", "Tilkaef"),
    ("Ninewa", "Al-Shikhan"),
    ("Erbil", "Makhmour"),
    ("Diyala", "Khanaqin"),
    ("Salah Al-Din", "Tooz Khurmato"),
}
FIELD_PICKS = (
    ("Rumaila", "Rumaila Oil Field (Iraq)", "field"),
    ("West Qurna", "Qurna West 1 Oil and Gas Field (Iraq)", "field"),
    ("West Qurna 2", "Qurna West 2 Oil Field (Iraq)", "field"),
    ("Majnoon", "Majnoon Oil and Gas Field (Iraq)", "field"),
    ("Zubair", "Zubair Oil and Gas Field (Iraq)", "field"),
    ("Kirkuk / Baba Gurgur", "Kirkuk Oil Field (Iraq)", "field"),
    ("Baba Gurgur", "Baba Oil and Gas Field (Iraq)", "field"),
    ("Khor Mor", "Khor Mor Oil and Gas Field (Iraq)", "field"),
    ("Bai Hassan", "Bai Hassan Oil Field (Iraq)", "field"),
)
# Khurmala is the northern Kirkuk dome. GEM GOGET has no separate field row.
# Coordinates follow the published Khormala / Khurmala site in Erbil governorate.
KHURMALA = {
    "name": "Khurmala",
    "kind": "field",
    "lat": 35.970182,
    "lon": 43.774447,
    "source": "Global Energy Monitor, Khormala / Khurmala site, CC BY 4.0",
    "note": "Northern dome of the Kirkuk field. GEM GOGET March 2026 has no separate Khurmala field row.",
}


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    request = Request(url, headers={"User-Agent": "osint-hotspot-map-iraq-layers"})
    with urlopen(request, timeout=90) as response:
        dest.write_bytes(response.read())
    return dest


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def geom_of(feature: dict[str, Any]) -> BaseGeometry:
    geom = make_valid(shape(feature["geometry"]))
    if geom.is_empty:
        raise ValueError("Empty geometry")
    return geom


def simplify(geom: BaseGeometry, tolerance: float) -> BaseGeometry:
    simple = make_valid(geom.simplify(tolerance, preserve_topology=True))
    return simple if not simple.is_empty else geom


def round_coords(obj: Any, digits: int = 5) -> Any:
    if isinstance(obj, float):
        return round(obj, digits)
    if isinstance(obj, list):
        return [round_coords(item, digits) for item in obj]
    if isinstance(obj, tuple):
        return [round_coords(item, digits) for item in obj]
    return obj


def polygonal(geom: BaseGeometry) -> bool:
    return geom.geom_type in {"Polygon", "MultiPolygon"}


def feature(geom: BaseGeometry, properties: dict[str, Any], tolerance: float | None = None) -> dict[str, Any]:
    cleaned = make_valid(geom)
    if tolerance and polygonal(cleaned):
        cleaned = make_valid(cleaned.simplify(tolerance, preserve_topology=True))
    if polygonal(cleaned):
        cleaned = make_valid(cleaned.buffer(0))
    geo = mapping(cleaned)
    if "coordinates" in geo:
        geo["coordinates"] = round_coords(geo["coordinates"], 6)
        cleaned = make_valid(shape(geo))
        if polygonal(cleaned):
            cleaned = make_valid(cleaned.buffer(0))
        geo = mapping(cleaned)
    return {"type": "Feature", "properties": properties, "geometry": geo}


def collection(features: list[dict[str, Any]], properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "FeatureCollection", "properties": properties, "features": features}


def write_geojson(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote {path.relative_to(ROOT)} ({path.stat().st_size} bytes, {len(payload['features'])} features)")


def projector():
    lat0 = math.radians(33.0)
    kx = 111320.0 * math.cos(lat0)
    ky = 110540.0

    def to_m(coords):
        out = coords.copy()
        out[:, 0] = coords[:, 0] * kx
        out[:, 1] = coords[:, 1] * ky
        return out

    def to_deg(coords):
        out = coords.copy()
        out[:, 0] = coords[:, 0] / kx
        out[:, 1] = coords[:, 1] / ky
        return out

    return to_m, to_deg


TO_M, TO_DEG = projector()


def buffer_km(geom: BaseGeometry, km: float) -> BaseGeometry:
    return shapely.transform(shapely.transform(geom, TO_M).buffer(km * 1000.0), TO_DEG)


def country_geom(ne: dict[str, Any], iso: str) -> BaseGeometry:
    for item in ne["features"]:
        props = item.get("properties") or {}
        if iso in {props.get("ISO_A3"), props.get("ADM0_A3")}:
            return geom_of(item)
    raise KeyError(iso)


def shared_border(left: BaseGeometry, right: BaseGeometry) -> BaseGeometry:
    return left.boundary.intersection(right.buffer(0.02))


def district_index(adm2: dict[str, Any]) -> dict[tuple[str, str], BaseGeometry]:
    index: dict[tuple[str, str], BaseGeometry] = {}
    for item in adm2["features"]:
        props = item["properties"]
        index[(props["adm1_name"], props["adm2_name"])] = geom_of(item)
    return index


def gov_index(adm1: dict[str, Any]) -> dict[str, BaseGeometry]:
    index: dict[str, BaseGeometry] = {}
    for item in adm1["features"]:
        raw = item["properties"]["adm1_name"]
        index[raw] = geom_of(item)
        index[ADM1_NAMES[raw]] = index[raw]
    return index


def union(geoms: list[BaseGeometry]) -> BaseGeometry:
    return make_valid(unary_union([item for item in geoms if item and not item.is_empty]))


def difference(base: BaseGeometry, cut: BaseGeometry) -> BaseGeometry:
    if base.is_empty:
        return base
    if cut.is_empty:
        return base
    return make_valid(base.difference(cut))


def build_admin(adm1: dict[str, Any], adm2: dict[str, Any]) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    for item in adm1["features"]:
        props = item["properties"]
        name = ADM1_NAMES[props["adm1_name"]]
        features.append(
            feature(
                geom_of(item),
                {
                    "layer": "admin",
                    "admin_level": 1,
                    "id": props["adm1_pcode"],
                    "name": name,
                    "name_ar": props.get("adm1_name1"),
                    "cod_name": props["adm1_name"],
                    "kurdistan_region": name in KURDISTAN,
                    "note": (
                        "Kurdistan Region governorate"
                        if name in KURDISTAN
                        else "Federal Iraq governorate"
                    ),
                    "source": "OCHA HDX COD-AB IRQ",
                    "licence": "CC BY-IGO",
                },
                0.008,
            )
        )
    for item in adm2["features"]:
        props = item["properties"]
        gov = ADM1_NAMES[props["adm1_name"]]
        district = props["adm2_name"]
        display = "Halabja" if district == "Halabcha" else district.replace("-", " ")
        features.append(
            feature(
                geom_of(item),
                {
                    "layer": "admin",
                    "admin_level": 2,
                    "id": props["adm2_pcode"],
                    "name": display,
                    "name_ar": props.get("adm2_name1"),
                    "governorate": gov,
                    "cod_name": district,
                    "kurdistan_region": gov in KURDISTAN or district == "Halabcha",
                    "note": (
                        "Halabja district. The Kurdistan Region recognises Halabja as a governorate; COD-AB ADM1 keeps 18 governorates."
                        if district == "Halabcha"
                        else "District"
                    ),
                    "source": "OCHA HDX COD-AB IRQ",
                    "licence": "CC BY-IGO",
                },
                0.006,
            )
        )
    return collection(
        features,
        {
            "title": "Iraq administrative boundaries",
            "source": "https://data.humdata.org/dataset/cod-ab-irq",
            "licence": "Creative Commons Attribution for Intergovernmental Organisations (CC BY-IGO)",
            "attribution": "OCHA / Iraq Central Statistics Office, COD-AB IRQ, CC BY-IGO",
            "governorates": 18,
            "districts": 101,
            "spelling": "Salah al-Din",
            "kurdistan_region": ["Duhok", "Erbil", "Sulaymaniyah", "Halabja"],
        },
    )


def build_fcdo(adm1: dict[str, Any], adm2: dict[str, Any], ne: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    govs = gov_index(adm1)
    districts = district_index(adm2)
    iraq = country_geom(ne, "IRQ")
    iran = shared_border(iraq, country_geom(ne, "IRN"))
    saudi = shared_border(iraq, country_geom(ne, "SAU"))
    kuwait = shared_border(iraq, country_geom(ne, "KWT"))

    all_parts: list[BaseGeometry] = [govs[name] for name in ALL_TRAVEL_GOVS]
    for district in ANBAR_WEST_DISTRICTS:
        all_parts.append(districts[("Al-Anbar", district)])
    ramadi = districts[("Al-Anbar", "Al-Ramadi")]
    ramadi_city = buffer_km(Point(43.305, 33.4256), 8)
    west_of_ramadi = make_valid(ramadi.intersection(box(38.5, 29.0, 43.28, 36.5)))
    all_parts.append(difference(west_of_ramadi, ramadi_city))
    for key, geom in districts.items():
        if key[0] == "Diyala" and key[1] != "Baquba":
            all_parts.append(geom)
    all_parts.append(districts[("Baghdad", "Al-Thawra")])
    jurf = buffer_km(Point(44.048, 32.888), 4.5)
    all_parts.append(jurf.intersection(govs["Babil"]))
    iran_strip = buffer_km(iran, 5).intersection(union([govs["Wasit"], govs["Maysan"], govs["Basra"]]))
    saudi_kuwait = buffer_km(union([saudi, kuwait]), 5).intersection(iraq)
    all_parts.extend([iran_strip, saudi_kuwait])
    all_travel = union(all_parts)

    essential_govs = [
        "Muthanna",
        "Qadisiyyah",
        "Anbar",
        "Babil",
        "Baghdad",
        "Basra",
        "Dhi Qar",
        "Karbala",
        "Maysan",
        "Najaf",
        "Wasit",
        "Diyala",
        "Duhok",
        "Erbil",
        "Sulaymaniyah",
    ]
    essential = difference(union([govs[name] for name in essential_govs]), all_travel)
    highway_34 = LineString([(44.366, 33.315), (44.45, 33.52), (44.644, 33.748)])
    highway_2 = LineString([(44.644, 33.748), (44.52, 34.55), (44.42, 35.47), (44.01, 36.19)])
    corridors = buffer_km(union([highway_34, highway_2]), 3).intersection(iraq)

    rules = {
        "title": "FCDO Iraq travel advice zones",
        "source": "https://www.gov.uk/foreign-travel-advice/iraq",
        "map_pdf": "https://assets.publishing.service.gov.uk/media/6a3502166422bec01b1177fc/FCDO__TA__048_-_Iraq_Travel_Advice_Ed12.pdf",
        "licence": "Open Government Licence v3.0",
        "attribution": "Contains FCDO travel advice, Open Government Licence v3.0",
        "as_of": "2026-12-22",
        "still_current_at": "2027-01-01",
        "method": (
            "Polygons follow the written FCDO advice current on 1 January 2027, "
            "checked against the June 2026 FCDO briefing map. Governorate and district "
            "shapes come from COD-AB. Border strips are 5 km buffers. Highway 34 and "
            "Highway 2 are 3 km schematic corridors. Ramadi city, Baqubah district, "
            "Sadr City (Al-Thawra) and Jurf al-Sakr are cut out or added as described."
        ),
        "against_all_travel": [
            "Anbar west of Ramadi city, using western districts and the western part of Al-Ramadi district",
            "Diyala except Baquba district",
            "Kirkuk, Nineveh and Salah al-Din governorates",
            "Jurf al-Sakr town, Babil",
            "Sadr City, mapped as Al-Thawra district, Baghdad",
            "Within 5 km of the Iran border in Wasit, Maysan and Basra",
            "Within 5 km of the Saudi Arabia and Kuwait borders",
        ],
        "against_all_but_essential": [
            "Remainder of Muthanna, Anbar, Basra, Maysan, Najaf and Wasit",
            "Qadisiyyah, Dhi Qar, Karbala",
            "Babil except Jurf al-Sakr",
            "Baghdad except Sadr City",
            "Baquba district",
            "Kurdistan Region - Duhok, Erbil, Sulaymaniyah, including Halabja district",
            "Highway 34 Baghdad-Baqubah and Highway 2 Baqubah-Erbil corridors",
        ],
        "caveats": [
            "These polygons are a maintainable digitisation for briefing maps, not an official FCDO GIS product.",
            "Baqubah is represented by Baquba district, which is larger than the city.",
            "Ramadi city is an 8 km cut-out around the city centre.",
            "The June 2026 map and the 22 December 2026 written advice should be re-checked when FCDO updates Iraq.",
        ],
    }
    geo = collection(
        [
            feature(
                all_travel,
                {
                    "layer": "fcdo",
                    "zone": "all-travel",
                    "name": "Advise against all travel",
                    "style": "hatched-red",
                    "source": rules["source"],
                    "as_of": rules["as_of"],
                    "licence": rules["licence"],
                },
                0.006,
            ),
            feature(
                essential,
                {
                    "layer": "fcdo",
                    "zone": "all-but-essential",
                    "name": "Advise against all but essential travel",
                    "style": "hatched-amber",
                    "source": rules["source"],
                    "as_of": rules["as_of"],
                    "licence": rules["licence"],
                },
                0.006,
            ),
            feature(
                corridors,
                {
                    "layer": "fcdo",
                    "zone": "all-but-essential",
                    "name": "Highway 34 and Highway 2 corridors",
                    "style": "hatched-amber",
                    "source": rules["source"],
                    "as_of": rules["as_of"],
                    "licence": rules["licence"],
                    "note": "Schematic 3 km corridors for Highway 34 Baghdad-Baqubah and Highway 2 Baqubah-Erbil.",
                },
                0.004,
            ),
        ],
        {k: rules[k] for k in ("title", "source", "licence", "attribution", "as_of", "still_current_at")},
    )
    return geo, rules


def pick_asset(rows: list[dict[str, Any]], name: str) -> dict[str, Any]:
    for row in rows:
        if row.get("name") == name:
            return row
    raise KeyError(name)


def build_energy(assets: list[dict[str, Any]], pipelines: dict[str, Any]) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    for label, source_name, kind in FIELD_PICKS:
        row = pick_asset(assets, source_name)
        features.append(
            feature(
                Point(float(row["lon"]), float(row["lat"])),
                {
                    "layer": "energy",
                    "kind": kind,
                    "name": label,
                    "source_name": source_name,
                    "status": row.get("status"),
                    "operator": row.get("operator"),
                    "source": row.get("source"),
                    "licence": "CC BY 4.0",
                },
            )
        )
    features.append(
        feature(
            Point(KHURMALA["lon"], KHURMALA["lat"]),
            {
                "layer": "energy",
                "kind": "field",
                "name": KHURMALA["name"],
                "source_name": KHURMALA["source"],
                "note": KHURMALA["note"],
                "source": KHURMALA["source"],
                "licence": "CC BY 4.0",
            },
        )
    )
    baiji = pick_asset(assets, "242 - Oil Refineries Administration - Baiji")
    features.append(
        feature(
            Point(float(baiji["lon"]), float(baiji["lat"])),
            {
                "layer": "energy",
                "kind": "refinery",
                "name": "Baiji refinery",
                "source_name": baiji["name"],
                "source": baiji.get("source"),
                "licence": "Public domain - US Government work, NETL GOGI",
            },
        )
    )
    terminal = pick_asset(assets, "AL BASRAH")
    features.append(
        feature(
            Point(float(terminal["lon"]), float(terminal["lat"])),
            {
                "layer": "energy",
                "kind": "terminal",
                "name": "Basra oil terminal",
                "source_name": terminal["name"],
                "note": "NETL GOGI lists this port as AL BASRAH. Offshore Al Basrah Oil Terminal berths sit further south in the Gulf.",
                "source": terminal.get("source"),
                "licence": "Public domain - US Government work, NETL GOGI",
            },
        )
    )
    for item in pipelines["features"]:
        props = item.get("properties") or {}
        if props.get("name") != "Kirkuk-Ceyhan Oil Pipeline":
            continue
        features.append(
            feature(
                geom_of(item),
                {
                    "layer": "energy",
                    "kind": "pipeline",
                    "name": "Kirkuk-Ceyhan pipeline",
                    "status": props.get("status"),
                    "operator": props.get("operator"),
                    "pipeline_id": props.get("pipeline_id"),
                    "source": "Global Energy Monitor, Global Oil Infrastructure Tracker",
                    "licence": "CC BY 4.0",
                    "note": "GEM route accuracy varies. Treat the line as a schematic export route.",
                },
                0.01,
            )
        )
    return collection(
        features,
        {
            "title": "Iraq oil and energy infrastructure",
            "attribution": (
                "Global Energy Monitor, Global Oil and Gas Extraction Tracker, March 2026, CC BY 4.0. "
                "Global Energy Monitor, Global Oil Infrastructure Tracker, CC BY 4.0. "
                "NETL Global Oil and Gas Infrastructure, public domain."
            ),
            "licence": "CC BY 4.0 and US public domain",
        },
    )


def build_disputed(adm1: dict[str, Any], adm2: dict[str, Any]) -> dict[str, Any]:
    districts = district_index(adm2)
    govs = gov_index(adm1)
    parts: list[tuple[str, BaseGeometry]] = [("Kirkuk governorate", govs["Kirkuk"])]
    labels = {
        ("Ninewa", "Sinjar"): "Sinjar",
        ("Ninewa", "Al-Hamdaniya"): "Nineveh Plains - Hamdaniya",
        ("Ninewa", "Tilkaef"): "Nineveh Plains - Tel Kaif",
        ("Ninewa", "Al-Shikhan"): "Nineveh Plains - Shekhan",
        ("Erbil", "Makhmour"): "Makhmour",
        ("Diyala", "Khanaqin"): "Khanaqin",
        ("Salah Al-Din", "Tooz Khurmato"): "Tuz Khurmatu",
    }
    for key, label in labels.items():
        parts.append((label, districts[key]))
    features = [
        feature(
            geom,
            {
                "layer": "disputed",
                "name": label,
                "label": "indicative",
                "article": "Article 140",
                "note": "Indicative disputed territory. This is not a legal boundary.",
                "source": "Digitised from COD-AB districts named in Article 140 commentary",
                "licence": "Derived from CC BY-IGO COD-AB",
            },
            0.006,
        )
        for label, geom in parts
    ]
    return collection(
        features,
        {
            "title": "Kurdistan disputed territories - indicative",
            "label": "indicative",
            "attribution": "Indicative overlay derived from OCHA COD-AB IRQ districts, CC BY-IGO",
            "caveat": "Article 140 areas are disputed. These polygons are indicative briefing shapes only.",
        },
    )


def build_incidents() -> dict[str, Any]:
    return collection(
        [],
        {
            "title": "Iraq security-incident pins",
            "layer": "incidents",
            "source": "Emerald operations-room snapshot",
            "note": (
                "The live map draws current verified security-incident pins. "
                "This file is the PDF export schema. Replace features with the current snapshot before producing a brief map."
            ),
            "schema": {
                "label": "Incident title",
                "rating": "LOW, MEDIUM, HIGH or EXTREME",
                "kind": "Incident category",
                "date": "ISO date when known",
            },
        },
    )


def ensure_sources() -> dict[str, Path]:
    CACHE.mkdir(parents=True, exist_ok=True)
    zip_path = download(HDX_ZIP, CACHE / "irq_admin_boundaries.geojson.zip")
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(CACHE)
    return {
        "adm1": CACHE / "irq_admin1.geojson",
        "adm2": CACHE / "irq_admin2.geojson",
        "ne": download(NE_URL, CACHE / "ne_10m_admin_0_countries.geojson"),
        "pipes": download(PIPE_URL, CACHE / "pipelines.geojson"),
        "assets": download(ASSET_URL, CACHE / "assets_open.parquet"),
    }


def load_assets(path: Path) -> list[dict[str, Any]]:
    import pandas as pd

    frame = pd.read_parquet(path)
    iraq = frame[frame.country_iso3.eq("IRQ")]
    return iraq.to_dict("records")


def main() -> None:
    paths = ensure_sources()
    adm1 = load_json(paths["adm1"])
    adm2 = load_json(paths["adm2"])
    ne = load_json(paths["ne"])
    pipes = load_json(paths["pipes"])
    assets = load_assets(paths["assets"])
    OUT.mkdir(parents=True, exist_ok=True)
    write_geojson(OUT / "01-admin-boundaries.geojson", build_admin(adm1, adm2))
    fcdo_geo, fcdo_rules = build_fcdo(adm1, adm2, ne)
    write_geojson(OUT / "02-fcdo-travel-advice.geojson", fcdo_geo)
    (OUT / "02-fcdo-travel-advice.json").write_text(json.dumps(fcdo_rules, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_geojson(OUT / "03-security-incidents.geojson", build_incidents())
    write_geojson(OUT / "04-oil-energy.geojson", build_energy(assets, pipes))
    write_geojson(OUT / "05-kurdistan-disputed-territories.geojson", build_disputed(adm1, adm2))


if __name__ == "__main__":
    main()
