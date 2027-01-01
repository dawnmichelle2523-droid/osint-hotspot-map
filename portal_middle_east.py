"""Standalone Middle East site helpers.

The /middle-east pages read the same operations-room snapshot, library, and
viewer accounts as /operations. This module only scopes that shared payload
and decides who may open the Middle East site.
"""

from __future__ import annotations

from typing import Any

import portal_auth
import portal_clients
import portal_ops
import portal_store

ME_SCOPE = "me"
ME_AREA_IDS = ("me", "hormuz")
ME_SITE_PREFIX = "/middle-east"
ME_REGION_NAMES = ("Middle East",)
REPORT_TABS = {
    "daily": "daily",
    "flash": "flash",
    "weekly": "weekly",
    "monthly": "monthly",
}
THREAT_LEVEL_RATINGS = {
    "low": "LOW",
    "medium": "MEDIUM",
    "moderate": "MEDIUM",
    "high": "HIGH",
    "extreme": "EXTREME",
    "severe": "EXTREME",
    "critical": "EXTREME",
}


def normalize_scope(value: object) -> str:
    text = str(value or "").strip().lower()
    if text in {"", "operations", "all", "full", "portfolio"}:
        return ""
    if text in {"syria", "syria-only", "syria_only"}:
        return "syria"
    if text in {ME_SCOPE, "middle-east", "middle_east", "middle east", "me-only", "me_only"}:
        return ME_SCOPE
    if text in {"ksa", "saudi", "saudi-arabia", "saudi_arabia", "saudi arabia", "ksa-only", "ksa_only"}:
        return "ksa"
    if text in {"iraq", "iraq-only", "iraq_only", "republic of iraq", "republic-of-iraq"}:
        return "iraq"
    if text in {"sudan", "sudan-only", "sudan_only", "republic of sudan", "republic-of-sudan"}:
        return "sudan"
    if text in {"kenya", "kenya-only", "kenya_only", "republic of kenya", "republic-of-kenya"}:
        return "kenya"
    raise ValueError("Viewer scope must be syria, me, ksa, iraq, sudan, kenya, or left empty for the full operations room.")


def user_scope(user: dict[str, Any] | None) -> str:
    return str((user or {}).get("scope") or "").strip().lower()


def is_middle_east_only_viewer(user: dict[str, Any] | None) -> bool:
    return portal_auth.is_viewer(user) and user_scope(user) == ME_SCOPE


def client_covers_middle_east(client: dict[str, Any] | None) -> bool:
    if not client:
        return False
    for area in client.get("areas") or []:
        area_id = portal_clients.AREA_IDS.get(str(area).lower()) or portal_ops._area_id(area)
        if area_id in ME_AREA_IDS or area_id == "me":
            return True
        if portal_clients.area_matches("Middle East", [str(area)]):
            return True
    return False


def linked_client(user: dict[str, Any] | None, tenant: str = "emerald") -> dict[str, Any] | None:
    if not user or user.get("role") != "viewer" or not user.get("id"):
        return None
    slug = portal_store.get_viewer_client(tenant, str(user["id"]))
    if not slug:
        return None
    return portal_clients.get_client(tenant, slug)


def can_open_middle_east_site(user: dict[str, Any] | None, tenant: str = "emerald") -> bool:
    """Emerald staff and Middle East clients may open /middle-east. Other accounts may not."""
    if portal_auth.is_admin(user):
        return True
    if not portal_auth.is_viewer(user):
        return False
    if portal_auth.is_syria_only_viewer(user) or portal_auth.is_ksa_only_viewer(user) or portal_auth.is_iraq_only_viewer(user) or portal_auth.is_sudan_only_viewer(user) or portal_auth.is_kenya_only_viewer(user):
        return False
    client = linked_client(user, tenant)
    if is_middle_east_only_viewer(user):
        if client is None:
            linked = portal_store.get_viewer_client(tenant, str(user.get("id") or ""))
            return not linked
        return client_covers_middle_east(client)
    if client is not None:
        return client_covers_middle_east(client)
    return True


def document_is_middle_east(item: dict[str, Any] | None) -> bool:
    if not item:
        return False
    region = str(item.get("region") or "").strip()
    if not region:
        return False
    return portal_clients.area_matches(region, list(ME_REGION_NAMES)) or region.lower() in {"me", "middle east"}


def rewrite_document(item: dict[str, Any]) -> dict[str, Any]:
    public = dict(item)
    document_id = str(public.get("id") or "")
    if not document_id:
        return public
    public["open_path"] = f"/middle-east/reports/{document_id}"
    public["file_path"] = f"/middle-east/api/library/{document_id}/file"
    public["download_path"] = f"/middle-east/api/library/{document_id}/file?download=1"
    return public


def rewrite_documents(documents: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [rewrite_document(item) for item in documents or [] if document_is_middle_east(item)]


def rewrite_latest_pdf(area: dict[str, Any] | None) -> dict[str, Any]:
    scoped = dict(area or {})
    pdf = dict(scoped.get("latest_pdf") or {})
    document_id = str(pdf.get("id") or "")
    if document_id:
        pdf["open_path"] = f"{ME_SITE_PREFIX}/reports/{document_id}"
        scoped["latest_pdf"] = pdf
    elif pdf:
        scoped["latest_pdf"] = pdf
    return scoped


def filter_live(live: dict[str, Any] | None) -> dict[str, Any]:
    payload = dict(live or {})
    wanted = set(ME_AREA_IDS)
    payload["events"] = [item for item in (payload.get("events") or []) if set(item.get("areas") or []) & wanted]
    payload["operational"] = [
        item for item in (payload.get("operational") or []) if set(item.get("areas") or []) & wanted
    ]
    payload["count"] = len(payload["events"])
    by_area = payload.get("by_area")
    if isinstance(by_area, dict):
        payload["by_area"] = {area_id: by_area.get(area_id) or {} for area_id in ME_AREA_IDS if area_id in by_area}
    return payload


def _rating_word(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    mapped = THREAT_LEVEL_RATINGS.get(text.lower())
    if mapped:
        return mapped
    upper = text.upper()
    return upper if upper in {"LOW", "MEDIUM", "HIGH", "EXTREME"} else ""


def gulf_threat_levels(area_data: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Return Strait of Hormuz and Arabian Gulf threat levels when a source rating exists."""
    areas = area_data or {}
    hormuz_rating = _rating_word((areas.get("hormuz") or {}).get("rating"))
    disruption_level = ""
    try:
        import disruption_layer

        payload = disruption_layer.get_disruptions()
        for item in payload.get("maritime") or []:
            if str(item.get("id") or "") == "hormuz":
                disruption_level = _rating_word(item.get("threat_level") or item.get("severity"))
                break
    except Exception:
        disruption_level = ""
    rating = hormuz_rating or disruption_level
    if not rating:
        return []
    return [
        {"id": "hormuz", "label": "Strait of Hormuz", "rating": rating},
        {"id": "arabian-gulf", "label": "Arabian Gulf", "rating": rating},
    ]


def filter_payload(payload: dict[str, Any], tenant: str = "emerald") -> dict[str, Any]:
    """Keep Middle East and Strait of Hormuz picture data. Other countries stay out of /middle-east."""
    scoped = dict(payload)
    area_data = dict(scoped.get("area_data") or {})
    scoped["areas"] = [item for item in (scoped.get("areas") or []) if item.get("id") in ME_AREA_IDS]
    scoped["area_data"] = {area_id: rewrite_latest_pdf(area_data.get(area_id) or {}) for area_id in ME_AREA_IDS}
    scoped["live"] = filter_live(scoped.get("live") or {})
    documents = rewrite_documents(((scoped.get("library") or {}).get("documents") or []))
    scoped["library"] = {
        "documents": documents,
        "clients": scoped.get("library", {}).get("clients") or [],
        "count": len(documents),
    }
    assessments = dict(scoped.get("assessments") or {})
    scoped["assessments"] = {area_id: assessments[area_id] for area_id in ME_AREA_IDS if area_id in assessments}
    slots = []
    for item in scoped.get("country_slots") or []:
        area_id = str(item.get("area") or item.get("id") or item.get("area_id") or "")
        region = str(item.get("region") or item.get("name") or "")
        if area_id in ME_AREA_IDS or portal_clients.area_matches(region, list(ME_REGION_NAMES)):
            slots.append(item)
    scoped["country_slots"] = slots
    clients = []
    for item in ((scoped.get("client_directory") or {}).get("clients") or []):
        if client_covers_middle_east(item):
            clients.append(item)
    if "client_directory" in scoped:
        directory = dict(scoped.get("client_directory") or {})
        directory["clients"] = clients
        scoped["client_directory"] = directory
    if scoped.get("client_switcher"):
        switcher = dict(scoped.get("client_switcher") or {})
        switcher["clients"] = [item for item in (switcher.get("clients") or []) if client_covers_middle_east(item)]
        scoped["client_switcher"] = switcher
    featured = []
    for item in scoped.get("featured_reports") or []:
        if document_is_middle_east(item) or not item.get("region"):
            featured.append(rewrite_document(item) if item.get("id") else item)
    if "featured_reports" in scoped:
        scoped["featured_reports"] = featured
    viewer = dict(scoped.get("viewer") or {})
    viewer["site"] = "middle-east"
    viewer["middle_east_only"] = bool(viewer.get("middle_east_only"))
    scoped["viewer"] = viewer
    scoped["site"] = "middle-east"
    scoped["gulf_threat_levels"] = gulf_threat_levels(scoped.get("area_data") or {})
    return scoped


def middle_east_login_next(target: str | None) -> bool:
    text = (target or "").strip()
    return text == "/middle-east" or text.startswith("/middle-east/") or text.startswith("/middle-east?")
