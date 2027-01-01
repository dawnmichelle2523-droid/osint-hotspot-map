#!/usr/bin/env python3
"""Build simplified Iraq map overlay assets from openly licensed sources.

Outputs live under static/portal/maps/ and are committed as static files.
Shapely is required only to rebuild the files; the site serves the committed GeoJSON.
"""

from __future__ import annotations

import json
import urllib.request
import zipfile
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, mapping, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "static" / "portal" / "maps"
CACHE = Path("/tmp/iraq-layers")

HDX_GEOJSON_ZIP = (
    "https://data.humdata.org/dataset/488bb3cd-3ce9-49d3-862a-3ce7975c63e1/"
    "resource/25e54f4c-8776-486a-80cd-b6675fc4d53c/download/irq_admin_boundaries.geojson.zip"
)
NE_COUNTRIES = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    "master/geojson/ne_50m_admin_0_countries.geojson"
)
OSM_PIPELINE = "https://www.openstreetmap.org/api/0.6/relation/1359538/full"

ADM1_NAMES = {
    "Al-Anbar": ("anbar", "Anbar", "federal"),
    "Al-Basrah": ("basra", "Basra", "federal"),
    "Al-Muthanna": ("muthanna", "Muthanna", "federal"),
    "Al-Najaf": ("najaf", "Najaf", "federal"),
    "Al-Qadissiya": ("qadisiyyah", "Qadisiyyah", "federal"),
    "Al-Sulaymaniyah": ("sulaymaniyah", "Sulaymaniyah", "kurdistan"),
    "Babil": ("babil", "Babil", "federal"),
    "Baghdad": ("baghdad", "Baghdad", "federal"),
    "Duhok": ("duhok", "Duhok", "kurdistan"),
    "Diyala": ("diyala", "Diyala", "federal"),
    "Erbil": ("erbil", "Erbil", "kurdistan"),
    "Kerbala": ("karbala", "Karbala", "federal"),
    "Kirkuk": ("kirkuk", "Kirkuk", "federal"),
    "Maysan": ("maysan", "Maysan", "federal"),
    "Ninewa": ("nineveh", "Nineveh", "federal"),
    "Salah Al-Din": ("salah-ad-din", "Salah al-Din", "federal"),
    "Thi Qar": ("dhi-qar", "Dhi Qar", "federal"),
    "Wassit": ("wasit", "Wasit", "federal"),
}

ADM2_NAMES = {
    "Al-Falluja": "Fallujah",
    "Al-Kaim": "Al-Qa'im",
    "Al-Ramadi": "Ramadi",
    "Al-Rutba": "Rutba",
    "Ana": "Ana",
    "Haditha": "Haditha",
    "Heet": "Hit",
    "Halabcha": "Halabja",
    "Baquba": "Baqubah",
    "Khanaqin": "Khanaqin",
    "Makhmour": "Makhmour",
    "Sinjar": "Sinjar",
    "Al-Hamdaniya": "Hamdaniya",
    "Al-Shikhan": "Shekhan",
    "Tilkaef": "Tel Kaif",
    "Tooz Khurmato": "Tuz Khurmatu",
    "Al-Thawra": "Sadr City",
    "Telafar": "Tal Afar",
    "Al-Mosul": "Mosul",
    "Beygee": "Baiji",
    "Kerbela": "Karbala",
    "Al-Basrah": "Basra",
}


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    request = urllib.request.Request(url, headers={"User-Agent": "GeoRiskResearch/1.0"})
    with urllib.request.urlopen(request, timeout=90) as response:
        dest.write_bytes(response.read())
    return dest


def load_hdx() -> dict[str, dict]:
    zip_path = download(HDX_GEOJSON_ZIP, CACHE / "irq_admin_boundaries.geojson.zip")
    files = {}
    with zipfile.ZipFile(zip_path) as archive:
        for name in ("irq_admin0.geojson", "irq_admin1.geojson", "irq_admin2.geojson", "irq_admin3.geojson"):
            files[name] = json.loads(archive.read(name))
            (CACHE / name).write_bytes(archive.read(name))
    return files


def as_geom(feature: dict):
    geom = make_valid(shape(feature["geometry"]))
    if geom.is_empty:
        raise ValueError("Empty geometry")
    return geom


def round_coords(value, digits: int = 4):
    if isinstance(value, (list, tuple)):
        if value and isinstance(value[0], (int, float)):
            return [round(float(value[0]), digits), round(float(value[1]), digits)]
        return [round_coords(item, digits) for item in value]
    return value


def polygonal(geom):
    geom = make_valid(geom)
    if geom.is_empty:
        return None
    if geom.geom_type == "Polygon":
        return geom
    if geom.geom_type == "MultiPolygon":
        return geom
    if geom.geom_type == "GeometryCollection":
        parts = [part for part in geom.geoms if part.geom_type in {"Polygon", "MultiPolygon"} and not part.is_empty]
        if not parts:
            return None
        return unary_union(parts)
    return None


def simplify_geom(geom, tolerance: float):
    simplified = make_valid(geom.simplify(tolerance, preserve_topology=True))
    return polygonal(simplified) or polygonal(geom)


def feature(geom, properties: dict, tolerance: float) -> dict | None:
    cleaned = simplify_geom(geom, tolerance)
    if cleaned is None or cleaned.is_empty:
        return None
    geo = mapping(cleaned)
    geo["coordinates"] = round_coords(geo["coordinates"])
    return {"type": "Feature", "properties": properties, "geometry": geo}


def collection(features: list[dict], extra: dict | None = None) -> dict:
    payload = {"type": "FeatureCollection", "features": [item for item in features if item]}
    if extra:
        payload.update(extra)
    return payload


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote {path.relative_to(ROOT)} ({path.stat().st_size} bytes, {len(payload.get('features') or payload.get('zones') or [])} items)")


def km_buffer(geom, km: float):
    # Equirectangular approximation is sufficient for indicative 5 km strips.
    return geom.buffer(km / 111.32)


def index_features(fc: dict, key: str) -> dict[str, dict]:
    return {str((feat.get("properties") or {}).get(key) or ""): feat for feat in fc.get("features") or []}


def build_admin(hdx: dict[str, dict]) -> tuple[dict, dict]:
    adm1_features = []
    for feat in hdx["irq_admin1.geojson"]["features"]:
        raw = feat["properties"]["adm1_name"]
        gid, name, group = ADM1_NAMES[raw]
        adm1_features.append(
            feature(
                as_geom(feat),
                {
                    "id": gid,
                    "name": name,
                    "group": group,
                    "pcode": feat["properties"]["adm1_pcode"],
                    "source_name": raw,
                    "kurdistan_region": group == "kurdistan",
                },
                0.008,
            )
        )
    adm1 = collection(
        adm1_features,
        {
            "name": "Iraq ADM1 governorates",
            "source": "OCHA HDX COD-AB Iraq (irq_admin_boundaries)",
            "source_url": "https://data.humdata.org/dataset/cod-ab-irq",
            "licence": "CC BY-IGO",
            "attribution": "OCHA / Iraq Central Statistics Office, COD-AB, CC BY-IGO",
            "note": "18 official COD-AB governorates. Halabja is recognised as a governorate by the Kurdistan Region and appears in the ADM2 district layer. Kurdistan Region governorates on this layer are Duhok, Erbil and Sulaymaniyah.",
        },
    )

    adm2_features = []
    for feat in hdx["irq_admin2.geojson"]["features"]:
        props = feat["properties"]
        raw = props["adm2_name"]
        parent_raw = props["adm1_name"]
        parent_id, parent_name, group = ADM1_NAMES[parent_raw]
        name = ADM2_NAMES.get(raw, raw.replace("-", " "))
        adm2_features.append(
            feature(
                as_geom(feat),
                {
                    "id": props["adm2_pcode"],
                    "name": name,
                    "parent_id": parent_id,
                    "parent_name": parent_name,
                    "group": "kurdistan" if raw == "Halabcha" else group,
                    "pcode": props["adm2_pcode"],
                    "source_name": raw,
                    "halabja": raw == "Halabcha",
                },
                0.012,
            )
        )
    adm2 = collection(
        adm2_features,
        {
            "name": "Iraq ADM2 districts",
            "source": "OCHA HDX COD-AB Iraq (irq_admin_boundaries)",
            "source_url": "https://data.humdata.org/dataset/cod-ab-irq",
            "licence": "CC BY-IGO",
            "attribution": "OCHA / Iraq Central Statistics Office, COD-AB, CC BY-IGO",
        },
    )
    return adm1, adm2


def geom_by_name(fc: dict, key: str, name: str):
    for feat in fc["features"]:
        if (feat.get("properties") or {}).get(key) == name:
            return as_geom(feat)
    raise KeyError(name)


def build_fcdo(hdx: dict[str, dict], countries: dict) -> dict:
    adm1 = hdx["irq_admin1.geojson"]
    adm2 = hdx["irq_admin2.geojson"]
    adm3 = hdx["irq_admin3.geojson"]
    iraq = as_geom(hdx["irq_admin0.geojson"]["features"][0])

    def adm1_geom(name: str):
        return geom_by_name(adm1, "adm1_name", name)

    def adm2_geom(name: str):
        return geom_by_name(adm2, "adm2_name", name)

    def adm3_geom(name: str):
        return geom_by_name(adm3, "adm3_name", name)

    neighbours = {}
    for feat in countries["features"]:
        iso = (feat.get("properties") or {}).get("ISO_A3") or (feat.get("properties") or {}).get("ADM0_A3")
        if iso in {"IRN", "SAU", "KWT"}:
            neighbours[iso] = as_geom(feat)

    iran_strip = polygonal(iraq.intersection(km_buffer(neighbours["IRN"], 5.2)))
    saudi_strip = polygonal(iraq.intersection(km_buffer(neighbours["SAU"], 5.2)))
    kuwait_strip = polygonal(iraq.intersection(km_buffer(neighbours["KWT"], 5.2)))

    ramadi_city = Point(43.30, 33.42)
    ramadi_district = adm2_geom("Al-Ramadi")
    west_of_ramadi = ramadi_district.intersection(Polygon([
        (38.0, 31.0), (43.25, 31.0), (43.25, 35.2), (38.0, 35.2), (38.0, 31.0)
    ]))
    anbar_all = unary_union([
        adm2_geom("Al-Kaim"),
        adm2_geom("Al-Rutba"),
        adm2_geom("Ana"),
        adm2_geom("Haditha"),
        adm2_geom("Heet"),
        west_of_ramadi,
    ])
    baqubah_city = km_buffer(Point(44.64, 33.75), 7.0).intersection(adm1_geom("Diyala"))
    diyala_all = adm1_geom("Diyala").difference(baqubah_city)
    jurf = adm3_geom("Jurf Al-Sakhar")
    sadr = adm2_geom("Al-Thawra")
    iran_wasit_maysan_basra = iran_strip.intersection(
        unary_union([adm1_geom("Wassit"), adm1_geom("Maysan"), adm1_geom("Al-Basrah")])
    ) if iran_strip else None
    saudi_kuwait = unary_union([part for part in (saudi_strip, kuwait_strip) if part is not None])

    all_travel_parts = [
        anbar_all,
        diyala_all,
        adm1_geom("Kirkuk"),
        adm1_geom("Ninewa"),
        adm1_geom("Salah Al-Din"),
        jurf,
        sadr,
        iran_wasit_maysan_basra,
        saudi_kuwait,
    ]
    all_travel = polygonal(unary_union([part for part in all_travel_parts if part is not None and not part.is_empty]))

    highway_34 = LineString([(44.40, 33.32), (44.52, 33.48), (44.64, 33.75)])
    highway_2 = LineString([(44.64, 33.75), (44.55, 34.20), (44.40, 35.47), (44.15, 35.85), (44.01, 36.19)])
    essential_roads = unary_union([km_buffer(highway_34, 3.0), km_buffer(highway_2, 3.0)]).intersection(iraq)

    kri = unary_union([
        adm1_geom("Duhok"),
        adm1_geom("Erbil"),
        adm1_geom("Al-Sulaymaniyah"),
    ])
    essential_base = iraq.difference(all_travel)
    essential = polygonal(unary_union([essential_base, baqubah_city, essential_roads, kri]).intersection(iraq))
    # Keep all-travel senior to all-but-essential where they overlap, except named essential pockets.
    essential = polygonal(essential.difference(all_travel.difference(unary_union([baqubah_city, essential_roads]))))
    all_travel = polygonal(all_travel.difference(unary_union([baqubah_city, essential_roads])))

    zones = {
        "type": "FeatureCollection",
        "source": "UK FCDO Iraq travel advice",
        "source_url": "https://www.gov.uk/foreign-travel-advice/iraq",
        "map_url": "https://assets.publishing.service.gov.uk/media/6a3502166422bec01b1177fc/FCDO__TA__048_-_Iraq_Travel_Advice_Ed12.pdf",
        "licence": "Open Government Licence v3.0",
        "as_of": "2027-01-01",
        "advice_updated": "2026-12-22",
        "attribution": "Contains FCDO travel advice, digitised from the published GOV.UK text and FCDO briefing map. Open Government Licence v3.0.",
        "note": "Indicative polygons for briefing. They follow the FCDO written advice current on the as-of date and the FCDO Edition 12 map. They are not a substitute for the live GOV.UK page. Update this file when FCDO changes the advice.",
        "how_to_update": "Edit the area notes and, if needed, the zone FeatureCollections below, then set as_of and advice_updated. Rebuild with scripts/build_iraq_map_layers.py if the underlying COD-AB boundaries change.",
        "areas": {
            "all_travel": [
                "The parts of Anbar province which are west of, but not including Ramadi City",
                "Diyala province except for Baqubah City",
                "Kirkuk province",
                "Ninawa province",
                "Salah al-Din province",
                "Jurf al-Sakr town in Babil province",
                "Sadr City, part of Baghdad province",
                "Within 5km of areas that border Iran in Wasit, Maysan and Basra provinces",
                "Within 5km of Iraq's borders with Saudi Arabia and Kuwait",
            ],
            "all_but_essential": [
                "The remainder of Al-Muthanna province",
                "Al-Qadisiyyah province",
                "The remainder of Anbar province",
                "Babil province (except Jurf al-Sakr town)",
                "Baghdad province (except Sadr City)",
                "The remainder of Basra province, including Highways 1 and 8 and the Safwan-Kuwait border crossing",
                "Dhi Qar Province",
                "Karbala Province",
                "The remainder of Maysan province",
                "The remainder of Najaf province",
                "The remainder of Wasit province",
                "Baqubah City in Diyala province",
                "The road sections of Highway 34 between Baghdad and Baqubah, and Highway 2 between Baqubah and Erbil",
                "Kurdistan Region of Iraq",
            ],
        },
        "features": [
            feature(
                all_travel,
                {
                    "id": "all-travel",
                    "name": "Advise against all travel",
                    "level": "all-travel",
                    "style": "hatch-red",
                },
                0.01,
            ),
            feature(
                essential,
                {
                    "id": "all-but-essential",
                    "name": "Advise against all but essential travel",
                    "level": "all-but-essential",
                    "style": "hatch-amber",
                },
                0.01,
            ),
        ],
    }
    return zones


def parse_osm_pipeline(path: Path) -> LineString | None:
    import xml.etree.ElementTree as ET

    root = ET.parse(path).getroot()
    nodes = {node.get("id"): (float(node.get("lon")), float(node.get("lat"))) for node in root.findall("node")}
    lines = []
    for way in root.findall("way"):
        coords = [nodes[nd.get("ref")] for nd in way.findall("nd") if nd.get("ref") in nodes]
        iraq = [pt for pt in coords if pt[0] <= 43.6 and pt[1] <= 37.38]
        if len(iraq) >= 2:
            lines.append(LineString(iraq))
    if not lines:
        return None
    merged = unary_union(lines)
    if merged.geom_type == "LineString":
        return merged
    if merged.geom_type == "MultiLineString":
        longest = max(merged.geoms, key=lambda item: item.length)
        return longest
    return None


def build_energy(pipeline_path: Path) -> dict:
    sites = [
        ("rumaila", "Rumaila", "oilfield", 30.6550, 47.3328, "OSM way 1450382868 North Rumaila oil field"),
        ("west-qurna", "West Qurna", "oilfield", 30.8178, 47.3244, "OSM way 18138799 West Qurna 1 oil field"),
        ("majnoon", "Majnoon", "oilfield", 31.0800, 47.6210, "OSM relation 20151944 Majnoon oil field"),
        ("zubair", "Zubair", "oilfield", 30.4189, 47.6080, "Published field coordinate checked against OSM Az Zubayr district"),
        ("kirkuk-baba-gurgur", "Kirkuk / Baba Gurgur", "oilfield", 35.5264, 44.3504, "OSM node cluster for the Baba Gurgur eternal fire, Kirkuk field"),
        ("khor-mor", "Khor Mor", "oilfield", 35.1320, 44.8198, "OSM way 220224564 Khor Mor gas plant"),
        ("bai-hassan", "Bai Hassan", "oilfield", 35.6656, 43.9705, "OSM way 14027177832 Bai Hassan North"),
        ("khurmala", "Khurmala", "oilfield", 35.9668, 43.7657, "OSM way 243522833 Khurmala field"),
        ("baiji-refinery", "Baiji refinery", "refinery", 35.0086, 43.4986, "OSM way 287909762 Baiji refinery complex"),
        ("basra-oil-terminal", "Basra oil terminal", "terminal", 29.6848, 48.8052, "OSM node 2291409890 Al Basrah Oil Terminal"),
    ]
    features = []
    for sid, name, kind, lat, lng, source in sites:
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "id": sid,
                    "name": name,
                    "kind": kind,
                    "source": source,
                    "licence": "ODbL 1.0 (OpenStreetMap)",
                },
                "geometry": {"type": "Point", "coordinates": [round(lng, 4), round(lat, 4)]},
            }
        )

    pipeline = parse_osm_pipeline(pipeline_path)
    kirkuk_link = LineString([(44.3504, 35.5264), (44.10, 35.30), (43.70, 35.12), (43.4986, 35.0086)])
    if pipeline is None:
        pipeline = kirkuk_link
    else:
        pipeline = unary_union([pipeline, kirkuk_link])
    if pipeline.geom_type == "MultiLineString":
        coords = [round_coords(list(part.coords), 4) for part in pipeline.geoms]
        geometry = {"type": "MultiLineString", "coordinates": coords}
    else:
        simplified = pipeline.simplify(0.02, preserve_topology=True)
        geometry = {"type": "LineString", "coordinates": round_coords(list(simplified.coords), 4)}
    features.append(
        {
            "type": "Feature",
            "properties": {
                "id": "kirkuk-ceyhan",
                "name": "Kirkuk-Ceyhan pipeline",
                "kind": "pipeline",
                "source": "OpenStreetMap relation 1359538, Iraqi section, with a short Kirkuk-Baiji connector",
                "licence": "ODbL 1.0 (OpenStreetMap)",
                "note": "Iraqi stretch toward Fishkhabur. The line continues through Turkey to Ceyhan.",
            },
            "geometry": geometry,
        }
    )
    return collection(
        features,
        {
            "name": "Iraq oil and energy infrastructure",
            "source": "OpenStreetMap contributors",
            "source_url": "https://www.openstreetmap.org/copyright",
            "licence": "ODbL 1.0",
            "attribution": "© OpenStreetMap contributors, ODbL 1.0. Field locations checked against publicly listed coordinates.",
            "note": "Main oilfields, Baiji refinery, Basra oil terminal and the Kirkuk-Ceyhan pipeline. Positions are indicative.",
        },
    )


def build_article140(hdx: dict[str, dict]) -> dict:
    adm1 = hdx["irq_admin1.geojson"]
    adm2 = hdx["irq_admin2.geojson"]
    parts = [
        ("kirkuk", "Kirkuk", geom_by_name(adm1, "adm1_name", "Kirkuk")),
        ("sinjar", "Sinjar", geom_by_name(adm2, "adm2_name", "Sinjar")),
        (
            "nineveh-plains",
            "Nineveh Plains",
            unary_union([
                geom_by_name(adm2, "adm2_name", "Al-Hamdaniya"),
                geom_by_name(adm2, "adm2_name", "Al-Shikhan"),
                geom_by_name(adm2, "adm2_name", "Tilkaef"),
            ]),
        ),
        ("makhmour", "Makhmour", geom_by_name(adm2, "adm2_name", "Makhmour")),
        ("khanaqin", "Khanaqin", geom_by_name(adm2, "adm2_name", "Khanaqin")),
        ("tuz-khurmatu", "Tuz Khurmatu", geom_by_name(adm2, "adm2_name", "Tooz Khurmato")),
    ]
    features = []
    for pid, name, geom in parts:
        features.append(
            feature(
                geom,
                {
                    "id": pid,
                    "name": name,
                    "label": "indicative",
                    "status": "Article 140 disputed territory - indicative",
                },
                0.01,
            )
        )
    return collection(
        features,
        {
            "name": "Kurdistan disputed territories (Article 140)",
            "label": "indicative",
            "source": "OCHA HDX COD-AB Iraq districts and governorates, used as indicative extents only",
            "source_url": "https://data.humdata.org/dataset/cod-ab-irq",
            "licence": "CC BY-IGO",
            "attribution": "Indicative extents drawn from OCHA COD-AB units. Not a legal delimitation.",
            "note": "Indicative only. Article 140 disputed territories shown here are Kirkuk, Sinjar, the Nineveh Plains, Makhmour, Khanaqin and Tuz Khurmatu. These polygons follow administrative units and do not represent a settled boundary.",
        },
    )


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    hdx = load_hdx()
    countries = json.loads(download(NE_COUNTRIES, CACHE / "ne_50m_admin_0_countries.geojson").read_text(encoding="utf-8"))
    pipeline_path = download(OSM_PIPELINE, CACHE / "pipeline-full.osm")
    adm1, adm2 = build_admin(hdx)
    write_json(OUT / "iraq-adm1.geojson", adm1)
    write_json(OUT / "iraq-adm2.geojson", adm2)
    write_json(OUT / "iraq-fcdo-zones.json", build_fcdo(hdx, countries))
    write_json(OUT / "iraq-energy.geojson", build_energy(pipeline_path))
    write_json(OUT / "iraq-article140.geojson", build_article140(hdx))
    if len(adm1["features"]) != 18:
        raise SystemExit("ADM1 must contain 18 governorates")
    if len(adm2["features"]) != 101:
        raise SystemExit("ADM2 must contain 101 districts")


if __name__ == "__main__":
    main()
