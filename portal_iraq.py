"""Standalone Iraq site helpers.

The /iraq pages read the same operations-room snapshot, library, and viewer
accounts as /operations. This module only scopes that shared payload and
decides who may open the Iraq site.
"""

from __future__ import annotations

from typing import Any

import iraq_governorates
import portal_auth
import portal_clients
import portal_ops
import portal_store

IRAQ_SCOPE = "iraq"
IRAQ_AREA_IDS = ("iraq",)
IRAQ_SITE_PREFIX = "/iraq"
IRAQ_REGION_NAMES = ("Iraq",)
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


def is_iraq_only_viewer(user: dict[str, Any] | None) -> bool:
    return portal_auth.is_viewer(user) and user_scope(user) == IRAQ_SCOPE


def client_covers_iraq(client: dict[str, Any] | None) -> bool:
    if not client:
        return False
    for area in client.get("areas") or []:
        area_id = portal_clients.AREA_IDS.get(str(area).lower()) or portal_ops._area_id(area)
        if area_id in IRAQ_AREA_IDS:
            return True
        if portal_clients.area_matches("Iraq", [str(area)]):
            return True
        if iraq_governorates.normalize_governorate(area):
            return True
    return False


def linked_client(user: dict[str, Any] | None, tenant: str = "emerald") -> dict[str, Any] | None:
    if not user or user.get("role") != "viewer" or not user.get("id"):
        return None
    slug = portal_store.get_viewer_client(tenant, str(user["id"]))
    if not slug:
        return None
    return portal_clients.get_client(tenant, slug)


def can_open_iraq_site(user: dict[str, Any] | None, tenant: str = "emerald") -> bool:
    """Emerald staff and Iraq clients may open /iraq. Other accounts may not."""
    if portal_auth.is_admin(user):
        return True
    if not portal_auth.is_viewer(user):
        return False
    if (
        portal_auth.is_syria_only_viewer(user)
        or portal_auth.is_middle_east_only_viewer(user)
        or portal_auth.is_ksa_only_viewer(user)
        or portal_auth.is_sudan_only_viewer(user)
        or portal_auth.is_kenya_only_viewer(user)
    ):
        return False
    client = linked_client(user, tenant)
    if is_iraq_only_viewer(user):
        if client is None:
            linked = portal_store.get_viewer_client(tenant, str(user.get("id") or ""))
            return not linked
        return client_covers_iraq(client)
    if client is not None:
        return client_covers_iraq(client)
    return True


def document_is_iraq(item: dict[str, Any] | None) -> bool:
    if not item:
        return False
    if iraq_governorates.document_governorate(item):
        return True
    region = str(item.get("region") or "").strip()
    if not region:
        return False
    if iraq_governorates.normalize_governorate(region):
        return True
    return portal_clients.area_matches(region, list(IRAQ_REGION_NAMES)) or region.lower() in {
        "iraq",
        "republic of iraq",
    }


def document_matches_governorate(item: dict[str, Any] | None, governorate_id: str) -> bool:
    wanted = iraq_governorates.normalize_governorate(governorate_id)
    if not wanted or not item:
        return False
    return iraq_governorates.document_governorate(item) == wanted


def rewrite_document(item: dict[str, Any]) -> dict[str, Any]:
    public = dict(item)
    document_id = str(public.get("id") or "")
    if not document_id:
        return public
    public["open_path"] = f"/iraq/reports/{document_id}"
    public["file_path"] = f"/iraq/api/library/{document_id}/file"
    public["download_path"] = f"/iraq/api/library/{document_id}/file?download=1"
    return public


def rewrite_documents(documents: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [rewrite_document(item) for item in documents or [] if document_is_iraq(item)]


def filter_live(live: dict[str, Any] | None) -> dict[str, Any]:
    payload = dict(live or {})
    wanted = set(IRAQ_AREA_IDS)
    payload["events"] = [item for item in (payload.get("events") or []) if set(item.get("areas") or []) & wanted]
    payload["operational"] = [
        item for item in (payload.get("operational") or []) if set(item.get("areas") or []) & wanted
    ]
    payload["count"] = len(payload["events"])
    by_area = payload.get("by_area")
    if isinstance(by_area, dict):
        payload["by_area"] = {area_id: by_area.get(area_id) or {} for area_id in IRAQ_AREA_IDS if area_id in by_area}
    return payload


def filter_payload(payload: dict[str, Any], tenant: str = "emerald") -> dict[str, Any]:
    """Keep Iraq picture data. Other countries stay out of /iraq."""
    scoped = dict(payload)
    area_data = dict(scoped.get("area_data") or {})
    scoped["areas"] = [item for item in (scoped.get("areas") or []) if item.get("id") in IRAQ_AREA_IDS]
    scoped["area_data"] = {area_id: area_data.get(area_id) or {} for area_id in IRAQ_AREA_IDS}
    scoped["live"] = filter_live(scoped.get("live") or {})
    documents = rewrite_documents(((scoped.get("library") or {}).get("documents") or []))
    scoped["library"] = {
        "documents": documents,
        "clients": scoped.get("library", {}).get("clients") or [],
        "count": len(documents),
    }
    assessments = dict(scoped.get("assessments") or {})
    scoped["assessments"] = {area_id: assessments[area_id] for area_id in IRAQ_AREA_IDS if area_id in assessments}
    slots = []
    for item in scoped.get("country_slots") or []:
        area_id = str(item.get("area") or item.get("id") or item.get("area_id") or "")
        region = str(item.get("region") or item.get("name") or "")
        if area_id in IRAQ_AREA_IDS or portal_clients.area_matches(region, list(IRAQ_REGION_NAMES)):
            slots.append(item)
    scoped["country_slots"] = slots
    clients = []
    for item in ((scoped.get("client_directory") or {}).get("clients") or []):
        if client_covers_iraq(item):
            clients.append(item)
    if "client_directory" in scoped:
        directory = dict(scoped.get("client_directory") or {})
        directory["clients"] = clients
        scoped["client_directory"] = directory
    if scoped.get("client_switcher"):
        switcher = dict(scoped.get("client_switcher") or {})
        switcher["clients"] = [item for item in (switcher.get("clients") or []) if client_covers_iraq(item)]
        scoped["client_switcher"] = switcher
    featured = []
    for item in scoped.get("featured_reports") or []:
        if document_is_iraq(item) or not item.get("region"):
            featured.append(rewrite_document(item) if item.get("id") else item)
    if "featured_reports" in scoped:
        scoped["featured_reports"] = featured
    viewer = dict(scoped.get("viewer") or {})
    viewer["site"] = "iraq"
    viewer["iraq_only"] = bool(viewer.get("iraq_only"))
    scoped["viewer"] = viewer
    scoped["site"] = "iraq"
    scoped["iraq_governorates"] = iraq_governorates.catalogue()
    return scoped


def iraq_login_next(target: str | None) -> bool:
    text = (target or "").strip()
    return (
        text == "/iraq"
        or text.startswith("/iraq/")
        or text.startswith("/iraq?")
        or text == "/republic-of-iraq"
        or text.startswith("/republic-of-iraq/")
        or text.startswith("/republic-of-iraq?")
    )


def republic_of_iraq_alias_target(path: str) -> str:
    text = (path or "").strip() or "/republic-of-iraq"
    if text == "/republic-of-iraq" or text == "/republic-of-iraq/":
        return "/iraq"
    if text.startswith("/republic-of-iraq/"):
        return "/iraq/" + text[len("/republic-of-iraq/") :]
    return "/iraq"
