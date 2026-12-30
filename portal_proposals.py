"""Proposals and RFQs for the client operations room.

Content is loaded at runtime through the bearer-token API. Until details and
files are supplied, a section shows the known title and a documents-to-follow
state. Prices, dates and statuses are never invented.
"""

from __future__ import annotations

import re
from typing import Any

import portal_config
import portal_library as document_library
import portal_ops_room
import portal_store

SLUG_RE = re.compile(r"[^a-z0-9]+")


class ProposalError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _text(value: object, limit: int = 800) -> str:
    return " ".join(str(value or "").split())[:limit]


def _slug(value: object) -> str:
    return SLUG_RE.sub("-", str(value or "").strip().lower()).strip("-")[:80]


def _list(value: object) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip():
        return [value]
    return []


def _dates(value: object) -> list[dict[str, str]]:
    rows = []
    for item in _list(value):
        if isinstance(item, dict):
            date = _text(item.get("date"), 80)
            event = _text(item.get("event") or item.get("detail"), 400)
            if date or event:
                rows.append({"date": date, "event": event})
            continue
        text = _text(item, 400)
        if text:
            rows.append({"date": "", "event": text})
    return rows


def _strings(value: object, limit: int) -> list[str]:
    return [_text(item, limit) for item in _list(value) if _text(item, limit)]


def _kind(raw: dict[str, Any]) -> str:
    kind = _text(raw.get("kind"), 20).lower()
    if kind in {"proposal", "rfq"}:
        return kind
    title = _text(raw.get("title"), 180).lower()
    if "rfq" in title or "rfp" in title:
        return "rfq"
    return "proposal"


def _library_by_title(tenant: str) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for item in document_library.list_documents(tenant):
        title = _text(item.get("title"), 240).lower()
        if title and title not in found:
            found[title] = item
    return found


def _clean_document(raw: object, tenant: str, titles: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    if isinstance(raw, str):
        raw = {"document_id": raw}
    if not isinstance(raw, dict):
        return None
    title = _text(raw.get("title"), 240)
    document_id = _text(raw.get("document_id") or raw.get("id"), 64)
    view_document_id = _text(raw.get("view_document_id"), 64)
    if not document_id and title:
        matched = titles.get(title.lower())
        if matched:
            document_id = _text(matched.get("id"), 64)
    if not title and not document_id and not _text(raw.get("file"), 400):
        return None
    return {
        "title": title,
        "category": _text(raw.get("category"), 120) or "Document",
        "document_id": document_id,
        "view_document_id": view_document_id,
        "file": _text(raw.get("file"), 400),
        "view_pdf": _text(raw.get("view_pdf"), 400),
    }


def _clean_documents(raw: dict[str, Any], tenant: str) -> list[dict[str, Any]]:
    titles = _library_by_title(tenant)
    rows = []
    source = raw.get("documents")
    if not source and raw.get("document_ids"):
        source = raw.get("document_ids")
    for item in _list(source):
        cleaned = _clean_document(item, tenant, titles)
        if cleaned:
            rows.append(cleaned)
    return rows


def _clean_excluded(value: object) -> list[dict[str, Any]]:
    rows = []
    for item in _list(value):
        if not isinstance(item, dict):
            continue
        reason = _text(item.get("reason"), 240)
        try:
            count = int(item.get("count") or 0)
        except (TypeError, ValueError):
            count = 0
        if reason or count:
            rows.append({"reason": reason, "count": max(count, 0)})
    return rows


def _clean_item(raw: dict[str, Any], tenant: str, fallback_client: str = "") -> dict[str, Any]:
    title = _text(raw.get("title"), 240)
    slug = _slug(raw.get("slug") or raw.get("id") or title)
    if not slug or not title:
        raise ProposalError("A proposal slug and title are required.")
    client_name = _text(raw.get("client_name") or raw.get("client") or fallback_client, 160)
    client_slug = _slug(raw.get("client_slug") or client_name)
    scope = raw.get("scope_of_services")
    if scope is None:
        scope = raw.get("scope")
    return {
        "slug": slug,
        "kind": _kind(raw),
        "client_slug": client_slug,
        "client_name": client_name,
        "title": title,
        "reference": _text(raw.get("reference"), 120),
        "emerald_references": _strings(raw.get("emerald_references"), 120),
        "subtitle": _text(raw.get("subtitle"), 240),
        "date": _text(raw.get("date"), 80),
        "summary": _text(raw.get("summary"), 2000),
        "scope": _strings(scope, 500) if not isinstance(scope, str) else ([_text(scope, 2000)] if _text(scope, 2000) else []),
        "locations": _strings(raw.get("locations"), 240),
        "key_dates": _dates(raw.get("key_dates")),
        "commercial_headline": _text(raw.get("commercial_headline"), 1200),
        "commercial_note": _text(raw.get("commercial_note"), 800),
        "status": _text(raw.get("status"), 80),
        "documents": _clean_documents(raw, tenant),
        "excluded_documents": _clean_excluded(raw.get("excluded_documents")),
        "document_count": raw.get("document_count"),
    }


def _clean_section(raw: dict[str, Any], tenant: str, existing: dict[str, Any] | None = None) -> dict[str, Any]:
    base = dict(existing or {})
    base.update({key: raw[key] for key in raw if key != "tenant"})
    if "document_ids" in raw and "documents" not in raw:
        base["documents"] = raw.get("document_ids")
    section = _clean_item(base, tenant)
    items = []
    for item in _list(base.get("items")):
        if isinstance(item, dict):
            items.append(_clean_item(item, tenant, section["client_name"]))
    section["items"] = items
    if not section["client_slug"]:
        section["client_slug"] = _slug(base.get("id") or section["slug"])
    return section


def ensure_seeded(tenant: str = "emerald") -> list[dict[str, Any]]:
    return portal_store.list_ops_room_proposals(tenant)


def _documents_by_id(tenant: str) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for item in document_library.list_documents(tenant, include_governorates=True, limit=5000):
        document_id = str(item.get("id") or "")
        if document_id:
            found[document_id] = item
    return found


def _public_document(tenant: str, raw: dict[str, Any], documents: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    document_id = raw.get("document_id") or ""
    view_id = raw.get("view_document_id") or ""
    linked = None
    view = None
    lookup = documents if documents is not None else _documents_by_id(tenant)
    hidden = portal_store.hidden_library_ids(tenant)
    if document_id:
        document = lookup.get(document_id)
        if document and document.get("tenant") == tenant and document.get("id") not in hidden:
            linked = portal_ops_room.showcase_document(document)
    if view_id:
        document = lookup.get(view_id)
        if document and document.get("tenant") == tenant and document.get("id") not in hidden:
            view = portal_ops_room.showcase_document(document)
    open_target = view or linked
    return {
        "title": raw.get("title") or (linked or {}).get("title") or "Document",
        "category": raw.get("category") or "Document",
        "uploaded": bool(linked or view),
        "document_id": (linked or {}).get("id") or "",
        "view_document_id": (view or {}).get("id") or "",
        "open_path": (open_target or {}).get("open_path") or "",
        "download_path": (linked or open_target or {}).get("download_path") or "",
        "content_type": (linked or {}).get("content_type") or "",
    }


def _public_item(tenant: str, raw: dict[str, Any], documents: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    item = dict(raw)
    documents_out = [_public_document(tenant, doc, documents) for doc in raw.get("documents") or [] if isinstance(doc, dict)]
    documents = documents_out
    item["documents"] = documents
    item["document_ids"] = [doc["document_id"] for doc in documents if doc.get("document_id")]
    categories: dict[str, list[dict[str, Any]]] = {}
    for doc in documents:
        categories.setdefault(doc["category"], []).append(doc)
    item["document_groups"] = [{"category": name, "documents": rows} for name, rows in categories.items()]
    uploaded = any(doc.get("uploaded") for doc in documents)
    detailed = bool(
        item.get("summary")
        or item.get("scope")
        or item.get("locations")
        or item.get("key_dates")
        or item.get("commercial_headline")
        or item.get("commercial_note")
        or item.get("status")
        or documents
        or item.get("items")
    )
    item["documents_to_follow"] = not detailed
    item["files_pending"] = bool(documents) and not uploaded
    item["follow_message"] = "Documents to follow" if item["documents_to_follow"] else ""
    item.pop("file", None)
    return item


def public_proposal(tenant: str, raw: dict[str, Any], documents: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    lookup = documents if documents is not None else _documents_by_id(tenant)
    item = _public_item(tenant, raw, lookup)
    item["items"] = [_public_item(tenant, child, lookup) for child in raw.get("items") or [] if isinstance(child, dict)]
    if item["items"]:
        item["documents_to_follow"] = False
        item["follow_message"] = ""
    return item


def list_proposals(tenant: str = "emerald") -> list[dict[str, Any]]:
    documents = _documents_by_id(tenant)
    return [public_proposal(tenant, item, documents) for item in ensure_seeded(tenant)]


def get_proposal(tenant: str, slug: str) -> dict[str, Any] | None:
    key = _slug(slug)
    for item in list_proposals(tenant):
        if item["slug"] == key:
            return item
    return None


def _validate_documents(tenant: str, item: dict[str, Any]) -> None:
    for document in item.get("documents") or []:
        for key in ("document_id", "view_document_id"):
            document_id = document.get(key) or ""
            if not document_id:
                continue
            stored = document_library.get_document(document_id)
            if stored is None or stored.get("tenant") != tenant:
                raise ProposalError("One of the attached documents was not found.", 404)
    for child in item.get("items") or []:
        _validate_documents(tenant, child)


def save_proposal(tenant: str, raw: dict[str, Any]) -> dict[str, Any]:
    portal_store.refresh_from_blob(force=True)
    if portal_config.get_tenant(tenant) is None:
        raise ProposalError("Unknown tenant.")
    slug = _slug(raw.get("slug") or raw.get("id") or raw.get("title"))
    existing = None
    for item in portal_store.list_ops_room_proposals(tenant):
        if item.get("slug") == slug:
            existing = item
            break
    cleaned = _clean_section(raw, tenant, existing)
    _validate_documents(tenant, cleaned)
    stored = portal_store.save_ops_room_proposal(tenant, cleaned)
    return public_proposal(tenant, stored)


def save_proposals(tenant: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    saved = []
    for item in rows:
        if isinstance(item, dict):
            saved.append(save_proposal(tenant, item))
    return saved


def save_pack(tenant: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    sections = payload.get("sections")
    if not isinstance(sections, list):
        raise ProposalError("The proposal pack must include a sections list.")
    return save_proposals(tenant, sections)


def _client_keys(client_slug: str) -> set[str]:
    key = _slug(client_slug)
    return {key} if key else set()


def linked_document_ids(tenant: str) -> set[str]:
    ids: set[str] = set()

    def walk(item: dict[str, Any]) -> None:
        for document in item.get("documents") or []:
            if not isinstance(document, dict):
                continue
            for key in ("document_id", "view_document_id"):
                document_id = _text(document.get(key), 64)
                if document_id:
                    ids.add(document_id)
        for child in item.get("items") or []:
            if isinstance(child, dict):
                walk(child)

    for item in portal_store.list_ops_room_proposals(tenant):
        if isinstance(item, dict):
            walk(item)
    return ids


def proposals_for_client(tenant: str, client_slug: str) -> list[dict[str, Any]]:
    keys = _client_keys(client_slug)
    matched = []
    for item in list_proposals(tenant):
        names = {
            _slug(item.get("client_slug")),
            _slug(item.get("slug")),
            _slug(item.get("client_name")),
        }
        for child in item.get("items") or []:
            names.add(_slug(child.get("client_slug")))
            names.add(_slug(child.get("client_name")))
        if keys & {name for name in names if name}:
            matched.append(item)
    return matched
