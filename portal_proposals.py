"""Proposals and RFQs for the client operations room.

Until Dawn supplies the documents, each section shows only the known title
and a documents-to-follow state. Prices, dates and statuses are never invented.
"""

from __future__ import annotations

from typing import Any

import portal_config
import portal_library as document_library
import portal_ops_room
import portal_store

class ProposalError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _text(value: object, limit: int = 800) -> str:
    return " ".join(str(value or "").split())[:limit]


def _clean(raw: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    base = dict(existing or {})
    base.update({key: raw[key] for key in raw if key != "tenant"})
    slug = _text(base.get("slug"), 80).lower()
    title = _text(base.get("title"), 180)
    if not slug or not title:
        raise ProposalError("A proposal slug and title are required.")
    kind = _text(base.get("kind"), 20).lower() or "proposal"
    if kind not in {"proposal", "rfq"}:
        raise ProposalError("kind must be proposal or rfq.")
    document_ids = []
    for item in base.get("document_ids") or []:
        document_id = _text(item, 64)
        if document_id and document_id not in document_ids:
            document_ids.append(document_id)
    dates = base.get("key_dates") or []
    if isinstance(dates, str):
        dates = [dates]
    locations = base.get("locations") or []
    if isinstance(locations, str):
        locations = [locations]
    return {
        "slug": slug,
        "kind": kind,
        "client_slug": _text(base.get("client_slug"), 80).lower(),
        "client_name": _text(base.get("client_name"), 120),
        "title": title,
        "reference": _text(base.get("reference"), 80),
        "subtitle": _text(base.get("subtitle"), 240),
        "summary": _text(base.get("summary")),
        "scope": _text(base.get("scope")),
        "locations": [_text(item, 160) for item in locations if _text(item, 160)],
        "key_dates": [_text(item, 160) for item in dates if _text(item, 160)],
        "status": _text(base.get("status"), 80),
        "document_ids": document_ids,
    }


def ensure_seeded(tenant: str = "emerald") -> list[dict[str, Any]]:
    return portal_store.list_ops_room_proposals(tenant)


def _documents(tenant: str, document_ids: list[str]) -> list[dict[str, Any]]:
    rows = []
    for document_id in document_ids:
        document = document_library.get_document(document_id)
        if document is None or document.get("tenant") != tenant:
            continue
        if not portal_ops_room.document_visible(document, tenant):
            continue
        rows.append(portal_ops_room.showcase_document(document))
    return rows


def public_proposal(tenant: str, raw: dict[str, Any]) -> dict[str, Any]:
    item = _clean(raw)
    documents = _documents(tenant, item["document_ids"])
    ready = bool(item["summary"] or item["scope"] or item["locations"] or item["key_dates"] or item["status"] or documents)
    item["documents"] = documents
    item["documents_to_follow"] = not ready
    item["follow_message"] = "Documents to follow" if not ready else ""
    return item


def list_proposals(tenant: str = "emerald") -> list[dict[str, Any]]:
    return [public_proposal(tenant, item) for item in ensure_seeded(tenant)]


def get_proposal(tenant: str, slug: str) -> dict[str, Any] | None:
    key = _text(slug, 80).lower()
    for item in list_proposals(tenant):
        if item["slug"] == key:
            return item
    return None


def save_proposal(tenant: str, raw: dict[str, Any]) -> dict[str, Any]:
    if portal_config.get_tenant(tenant) is None:
        raise ProposalError("Unknown tenant.")
    ensure_seeded(tenant)
    slug = _text(raw.get("slug"), 80).lower()
    existing = None
    for item in portal_store.list_ops_room_proposals(tenant):
        if item.get("slug") == slug:
            existing = item
            break
    cleaned = _clean(raw, existing)
    for document_id in cleaned["document_ids"]:
        document = document_library.get_document(document_id)
        if document is None or document.get("tenant") != tenant:
            raise ProposalError("One of the attached documents was not found.", 404)
    stored = portal_store.save_ops_room_proposal(tenant, cleaned)
    return public_proposal(tenant, stored)


def save_proposals(tenant: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    saved = []
    for item in rows:
        if isinstance(item, dict):
            saved.append(save_proposal(tenant, item))
    return saved


def proposals_for_client(tenant: str, client_slug: str) -> list[dict[str, Any]]:
    key = _text(client_slug, 80).lower()
    return [item for item in list_proposals(tenant) if item.get("client_slug") == key]
