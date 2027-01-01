"""Standalone Syria site helpers.

The /syria pages read the same operations-room snapshot, library, and viewer
accounts as /operations. This module only scopes that shared payload and
decides who may open the Syria site.
"""

from __future__ import annotations

from typing import Any

import portal_auth
import portal_clients
import portal_ops
import portal_store
import syria_governorates

SYRIA_SCOPE = "syria"
SYRIA_AREA_IDS = ("syria", "dez")
SYRIA_SITE_PREFIX = "/syria"
REPORT_TABS = {
    "daily": "daily",
    "flash": "flash",
    "weekly": "weekly",
    "monthly": "monthly",
    "tra": "risk assessment",
    "risk": "risk assessment",
    "assessment": "risk assessment",
}


def normalize_scope(value: object) -> str:
    import portal_middle_east

    return portal_middle_east.normalize_scope(value)


def user_scope(user: dict[str, Any] | None) -> str:
    return str((user or {}).get("scope") or "").strip().lower()


def is_syria_only_viewer(user: dict[str, Any] | None) -> bool:
    return portal_auth.is_viewer(user) and user_scope(user) == SYRIA_SCOPE


def client_covers_syria(client: dict[str, Any] | None) -> bool:
    if not client:
        return False
    for area in client.get("areas") or []:
        area_id = portal_clients.AREA_IDS.get(str(area).lower()) or portal_ops._area_id(area)
        if area_id in SYRIA_AREA_IDS:
            return True
        if portal_clients.area_matches("Syria", [str(area)]) or portal_clients.area_matches("Deir ez-Zor", [str(area)]):
            return True
    return False


def linked_client(user: dict[str, Any] | None, tenant: str = "emerald") -> dict[str, Any] | None:
    if not user or user.get("role") != "viewer" or not user.get("id"):
        return None
    slug = portal_store.get_viewer_client(tenant, str(user["id"]))
    if not slug:
        return None
    return portal_clients.get_client(tenant, slug)


def can_open_syria_site(user: dict[str, Any] | None, tenant: str = "emerald") -> bool:
    """Emerald staff and Syria clients may open /syria. Other accounts may not."""
    if portal_auth.is_admin(user):
        return True
    if not portal_auth.is_viewer(user):
        return False
    if (
        portal_auth.is_middle_east_only_viewer(user)
        or portal_auth.is_ksa_only_viewer(user)
        or portal_auth.is_iraq_only_viewer(user)
        or portal_auth.is_sudan_only_viewer(user)
        or portal_auth.is_kenya_only_viewer(user)
    ):
        return False
    client = linked_client(user, tenant)
    if is_syria_only_viewer(user):
        if client is None:
            linked = portal_store.get_viewer_client(tenant, str(user.get("id") or ""))
            return not linked
        return client_covers_syria(client)
    if client is not None:
        return client_covers_syria(client)
    return True


def document_is_syria(item: dict[str, Any] | None) -> bool:
    if not item:
        return False
    governorate = str(item.get("governorate") or item.get("routed_governorate") or "").strip().lower()
    if governorate and syria_governorates.normalize_governorate(governorate):
        return True
    region = str(item.get("region") or "").strip()
    if not region:
        return False
    return portal_clients.area_matches(region, ["Syria", "Deir ez-Zor"])


def rewrite_document(item: dict[str, Any]) -> dict[str, Any]:
    public = dict(item)
    document_id = str(public.get("id") or "")
    if not document_id:
        return public
    public["open_path"] = f"/syria/reports/{document_id}"
    public["file_path"] = f"/syria/api/library/{document_id}/file"
    public["download_path"] = f"/syria/api/library/{document_id}/file?download=1"
    return public


def rewrite_documents(documents: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [rewrite_document(item) for item in documents or [] if document_is_syria(item)]


def rewrite_latest_pdf(area: dict[str, Any] | None) -> dict[str, Any]:
    scoped = dict(area or {})
    pdf = dict(scoped.get("latest_pdf") or {})
    document_id = str(pdf.get("id") or "")
    if document_id:
        pdf["open_path"] = f"{SYRIA_SITE_PREFIX}/reports/{document_id}"
        scoped["latest_pdf"] = pdf
    elif pdf:
        scoped["latest_pdf"] = pdf
    return scoped


def _live_item_is_syria(item: dict[str, Any] | None) -> bool:
    if not item:
        return False
    if set(item.get("areas") or []) & set(SYRIA_AREA_IDS):
        return True
    governorate = syria_governorates.normalize_governorate(
        item.get("governorate") or item.get("place") or item.get("location_name") or item.get("location")
    )
    if governorate:
        return True
    haystack = " ".join(
        str(item.get(key) or "")
        for key in ("governorate", "place", "location_name", "location", "label", "title", "country", "area_name")
    )
    return bool(syria_governorates.match_governorate_in_text(haystack))


def filter_live(live: dict[str, Any] | None) -> dict[str, Any]:
    payload = dict(live or {})
    wanted = set(SYRIA_AREA_IDS)
    payload["events"] = [item for item in (payload.get("events") or []) if _live_item_is_syria(item)]
    payload["operational"] = [
        item for item in (payload.get("operational") or []) if set(item.get("areas") or []) & wanted
    ]
    payload["count"] = len(payload["events"])
    by_area = payload.get("by_area")
    if isinstance(by_area, dict):
        payload["by_area"] = {area_id: by_area.get(area_id) or {} for area_id in SYRIA_AREA_IDS if area_id in by_area}
    return payload


def filter_payload(payload: dict[str, Any], tenant: str = "emerald") -> dict[str, Any]:
    """Keep Syria and Deir ez-Zor picture data. Other countries stay out of /syria."""
    scoped = dict(payload)
    area_data = dict(scoped.get("area_data") or {})
    scoped["areas"] = [item for item in (scoped.get("areas") or []) if item.get("id") in SYRIA_AREA_IDS]
    scoped["area_data"] = {area_id: rewrite_latest_pdf(area_data.get(area_id) or {}) for area_id in SYRIA_AREA_IDS}
    scoped["live"] = filter_live(scoped.get("live") or {})
    documents = rewrite_documents(((scoped.get("library") or {}).get("documents") or []))
    scoped["library"] = {
        "documents": documents,
        "clients": scoped.get("library", {}).get("clients") or [],
        "count": len(documents),
    }
    assessments = dict(scoped.get("assessments") or {})
    scoped["assessments"] = {area_id: assessments[area_id] for area_id in SYRIA_AREA_IDS if area_id in assessments}
    slots = []
    for item in scoped.get("country_slots") or []:
        area_id = str(item.get("area") or item.get("id") or item.get("area_id") or "")
        region = str(item.get("region") or item.get("name") or "")
        if area_id in SYRIA_AREA_IDS or portal_clients.area_matches(region, ["Syria", "Deir ez-Zor"]):
            slots.append(item)
    scoped["country_slots"] = slots
    clients = []
    for item in ((scoped.get("client_directory") or {}).get("clients") or []):
        if client_covers_syria(item):
            clients.append(item)
    if "client_directory" in scoped:
        directory = dict(scoped.get("client_directory") or {})
        directory["clients"] = clients
        scoped["client_directory"] = directory
    if scoped.get("client_switcher"):
        switcher = dict(scoped.get("client_switcher") or {})
        switcher["clients"] = [item for item in (switcher.get("clients") or []) if client_covers_syria(item)]
        scoped["client_switcher"] = switcher
    featured = []
    for item in scoped.get("featured_reports") or []:
        if document_is_syria(item) or not item.get("region"):
            featured.append(rewrite_document(item) if item.get("id") else item)
    if "featured_reports" in scoped:
        scoped["featured_reports"] = featured
    viewer = dict(scoped.get("viewer") or {})
    viewer["site"] = "syria"
    viewer["syria_only"] = bool(viewer.get("syria_only"))
    scoped["viewer"] = viewer
    scoped["site"] = "syria"
    return scoped


def syria_login_next(target: str | None) -> bool:
    text = (target or "").strip()
    return text == "/syria" or text.startswith("/syria/") or text.startswith("/syria?")
