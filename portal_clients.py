"""Client directory for the operations room.

Each client has its own section. A client section shows documents tagged to
that client plus general documents for the client's areas. It never shows
another client's tagged documents.
"""

from __future__ import annotations

import re
from typing import Any

import portal_config
import portal_library as document_library
import portal_ops_room
import portal_store

SLUG_RE = re.compile(r"[^a-z0-9]+")

AREA_IDS = {
    "syria": "syria",
    "deir ez-zor": "dez",
    "middle east": "me",
    "iraq": "iraq",
    "sudan": "sudan",
    "mali": "mali",
    "mali & côte d'ivoire": "mali",
    "mali and cote d'ivoire": "mali",
    "saudi arabia": "saudi",
    "cuba": "cuba",
    "lebanon": "lebanon",
    "uganda": "uganda",
    "kenya": "kenya",
    "kenyan": "kenya",
    "ke": "kenya",
    "ethiopia": "ethiopia",
    "et": "ethiopia",
    "ethiopian": "ethiopia",
    "cameroon": "cameroon",
    "cm": "cameroon",
    "cameroonian": "cameroon",
    "cameroun": "cameroon",
    "cotedivoire": "cotedivoire",
    "ivory coast": "cotedivoire",
    "ci": "cotedivoire",
    "côte d'ivoire": "cotedivoire",
    "côte d’ivoire": "cotedivoire",
    "cote d'ivoire": "cotedivoire",
    "cote divoire": "cotedivoire",
    "ivorian": "cotedivoire",
    "senegal": "senegal",
    "sn": "senegal",
    "senegalese": "senegal",
    "sénégal": "senegal",
    "madagascar": "madagascar",
    "mg": "madagascar",
    "malagasy": "madagascar",
    "egypt": "egypt",
    "eg": "egypt",
    "egyptian": "egypt",
    "nigeria": "nigeria",
    "ng": "nigeria",
    "nigerian": "nigeria",
    "benin": "benin",
    "bj": "benin",
    "beninese": "benin",
    "bénin": "benin",
    "rwanda": "rwanda",
    "rw": "rwanda",
    "rwandan": "rwanda",
    "rwandese": "rwanda",
    "ukraine": "ukraine",
    "ua": "ukraine",
    "ukrainian": "ukraine",
    "ukr": "ukraine",
    "iran": "iran",
    "ir": "iran",
    "iranian": "iran",
    "irn": "iran",
    "israel": "israel",
    "il": "israel",
    "israeli": "israel",
    "isr": "israel",
}

class ClientError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def slugify(value: object) -> str:
    text = SLUG_RE.sub("-", str(value or "").strip().lower()).strip("-")
    return text[:80]


def _text(value: object, limit: int = 160) -> str:
    return " ".join(str(value or "").split())[:limit]


def branding_for(entity: str, areas: list[str]) -> dict[str, str]:
    syria_areas = {"Syria", "Deir ez-Zor"}
    use_syria = "Syria" in (entity or "") and (not areas or any(area in syria_areas for area in areas))
    if use_syria and all(area in syria_areas or not area for area in areas):
        return {
            "entity": entity or "Emerald Solutions Syria",
            "logo": "/static/emerald-georiskglobal-dark-horizontal.png",
            "logo_alt": "Emerald GeoRiskGlobal",
        }
    if use_syria and any(area in syria_areas for area in areas) and any(area not in syria_areas for area in areas):
        return {
            "entity": entity or "Emerald Solutions Syria and Emerald Solutions Group",
            "logo": "/static/emerald-georiskglobal-dark-horizontal.png",
            "logo_alt": "Emerald GeoRiskGlobal",
        }
    return {
        "entity": entity or "Emerald Solutions Group",
        "logo": "/static/emerald-georiskglobal-dark-horizontal.png",
        "logo_alt": "Emerald GeoRiskGlobal",
    }


def public_client(raw: dict[str, Any]) -> dict[str, Any]:
    name = _text(raw.get("name"), 120)
    slug = slugify(raw.get("slug") or name)
    areas = [_text(item, 80) for item in (raw.get("areas") or []) if _text(item, 80)]
    aliases = [_text(item, 120) for item in (raw.get("aliases") or []) if _text(item, 120)]
    entity = _text(raw.get("entity"), 120)
    brand = branding_for(entity, areas)
    logo = _text(raw.get("logo"), 240)
    if raw.get("logo_stored"):
        logo = f"/portal/api/operations/clients/{slug}/logo"
    return {
        "slug": slug,
        "name": name,
        "entity": entity,
        "areas": areas,
        "aliases": aliases,
        "context": _text(raw.get("context"), 240),
        "group": _text(raw.get("group"), 80),
        "logo": logo,
        "logo_stored": bool(raw.get("logo_stored")),
        "logo_content_type": _text(raw.get("logo_content_type"), 80),
        "wordmark": name,
        "branding": brand,
        "onboarding": not areas,
    }


def ensure_seeded(tenant: str = "emerald") -> list[dict[str, Any]]:
    return [public_client(item) for item in portal_store.list_ops_room_clients(tenant)]


def list_clients(tenant: str = "emerald") -> list[dict[str, Any]]:
    return ensure_seeded(tenant)


def get_client(tenant: str, slug: str) -> dict[str, Any] | None:
    key = slugify(slug)
    for item in list_clients(tenant):
        if item["slug"] == key:
            return item
    return None


def save_client(tenant: str, raw: dict[str, Any]) -> dict[str, Any]:
    if portal_config.get_tenant(tenant) is None:
        raise ClientError("Unknown tenant.")
    client = public_client(raw)
    if not client["name"] or not client["slug"]:
        raise ClientError("A client name is required.")
    existing = None
    for item in portal_store.list_ops_room_clients(tenant):
        if item.get("slug") == client["slug"]:
            existing = item
            break
    if existing and existing.get("logo_stored") and not raw.get("logo"):
        client["logo_stored"] = True
        client["logo_content_type"] = existing.get("logo_content_type") or ""
        client["logo"] = f"/portal/api/operations/clients/{client['slug']}/logo"
    return public_client(portal_store.save_ops_room_client(tenant, client))


def client_matches(document_client: str, client: dict[str, Any]) -> bool:
    value = _text(document_client, 120).lower()
    if not value:
        return False
    names = {_text(client.get("name"), 120).lower()}
    names.update(_text(item, 120).lower() for item in (client.get("aliases") or []))
    return value in names


def area_matches(region: str, areas: list[str]) -> bool:
    key = _text(region, 80).lower()
    aliases = {
        "mali": "mali & côte d'ivoire",
        "mali & côte d'ivoire": "mali & côte d'ivoire",
    }
    wanted = {aliases.get(_text(area, 80).lower(), _text(area, 80).lower()) for area in areas}
    return aliases.get(key, key) in wanted or key in {_text(area, 80).lower() for area in areas}


def documents_for_client(tenant: str, client: dict[str, Any]) -> list[dict[str, Any]]:
    documents = portal_ops_room.list_showcase_documents(tenant, include_governorates=True)
    visible = []
    areas = client.get("areas") or []
    for item in documents:
        tagged = _text(item.get("client"), 120)
        if tagged:
            if client_matches(tagged, client):
                visible.append(item)
            continue
        if areas and area_matches(item.get("region") or "", areas):
            visible.append(item)
            continue
        governorate = str(item.get("governorate") or "").strip().lower()
        if governorate == "deir-ez-zor" and area_matches("Deir ez-Zor", areas):
            visible.append(item)
        elif governorate and governorate != "deir-ez-zor" and area_matches("Syria", areas):
            visible.append(item)
    return visible


def client_section(tenant: str, slug: str) -> dict[str, Any]:
    client = get_client(tenant, slug)
    if client is None:
        raise ClientError("Client not found.", 404)
    documents = documents_for_client(tenant, client)
    area_ids = []
    for area in client.get("areas") or []:
        area_id = AREA_IDS.get(area.lower())
        if area_id and area_id not in area_ids:
            area_ids.append(area_id)
    area_data = portal_ops_room.client_area_picture(tenant, area_ids)
    return {
        "ok": True,
        "client": client,
        "onboarding": bool(client.get("onboarding")),
        "area_ids": area_ids,
        "area_data": area_data,
        "documents": documents,
        "slots": report_slots(documents, client.get("areas") or []),
    }


def report_slots(documents: list[dict[str, Any]], areas: list[str]) -> list[dict[str, Any]]:
    types = (
        ("daily", "Daily"),
        ("weekly", "Weekly"),
        ("monthly", "Monthly"),
        ("risk assessment", "Risk assessment"),
        ("situation report", "Situation report"),
    )
    slots = []
    countries = areas or sorted({item.get("region") for item in documents if item.get("region")})
    for country in countries:
        for doc_type, label in types:
            matches = [
                item
                for item in documents
                if item.get("doc_type") == doc_type and area_matches(item.get("region") or "", [country])
            ]
            latest = matches[0] if matches else None
            slots.append(
                {
                    "country": country,
                    "doc_type": doc_type,
                    "label": label,
                    "issued": bool(latest),
                    "document": latest,
                    "status": "Issued" if latest else "Not yet issued",
                }
            )
    return slots


def country_report_slots(tenant: str, documents: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    documents = documents if documents is not None else portal_ops_room.list_showcase_documents(tenant)
    countries = [
        "Syria",
        "Deir ez-Zor",
        "Middle East",
        "Iraq",
        "Sudan",
        "Mali & Côte d'Ivoire",
        "Saudi Arabia",
        "Cuba",
        "Lebanon",
        "Uganda",
        "Kenya",
        "Ethiopia",
        "Cameroon",
        "Ivory Coast",
        "Senegal",
        "Madagascar",
        "Egypt",
        "Nigeria",
        "Benin",
        "Rwanda",
        "Ukraine",
        "Iran",
        "Israel",
    ]
    extra = sorted(
        {
            item.get("region")
            for item in documents
            if item.get("region") and item.get("region") not in countries and item.get("region") != "Mali"
        }
    )
    return report_slots(documents, countries + extra)


def save_clients(tenant: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    saved = []
    for item in rows:
        if isinstance(item, dict):
            saved.append(save_client(tenant, item))
    return saved


def store_logo(tenant: str, slug: str, payload: bytes, content_type: str) -> dict[str, Any]:
    client = get_client(tenant, slug)
    if client is None:
        raise ClientError("Client not found.", 404)
    if not payload:
        raise ClientError("A logo file is required.")
    if payload.startswith(b"\x89PNG"):
        content_type = "image/png"
    elif payload.startswith(b"\xff\xd8"):
        content_type = "image/jpeg"
    elif payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        content_type = "image/webp"
    if content_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise ClientError("Upload a PNG, JPEG or WebP logo.")
    if len(payload) > 2 * 1024 * 1024:
        raise ClientError("The logo is larger than 2 MB.")
    portal_store.save_client_logo(tenant, client["slug"], payload, content_type)
    client["logo_stored"] = True
    client["logo_content_type"] = content_type
    return save_client(tenant, client)


def read_logo(tenant: str, slug: str) -> tuple[bytes, str] | None:
    client = get_client(tenant, slug)
    if client is None or not client.get("logo_stored"):
        return None
    payload = portal_store.read_client_logo(tenant, client["slug"])
    if not payload:
        return None
    return payload, client.get("logo_content_type") or "image/png"


def directory_payload(tenant: str) -> dict[str, Any]:
    clients = list_clients(tenant)
    main = [item for item in clients if item.get("group") != "Weekly report recipients"]
    weekly = [item for item in clients if item.get("group") == "Weekly report recipients"]
    return {"ok": True, "clients": main, "weekly_recipients": weekly}
