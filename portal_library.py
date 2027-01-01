"""Private admin document library.

Stores Dawn's briefs, assessments, forecasts, and similar files. Uploading or
reading a library document never sends email, creates subscribers, or publishes
anything to the client report library. File bytes stay in local disk or private
Vercel Blob storage; the SQLite snapshot keeps metadata only.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime
from typing import Any

import portal_config
import portal_store
import syria_governorates

PDF_MAGIC = b"%PDF"
DOCX_MAGIC = b"PK"
DOC_MAGIC = b"\xd0\xcf\x11\xe0"
MAX_TITLE = 180
MAX_CLIENT = 120
MAX_NOTE = 400
MAX_FILENAME = 180
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

DOC_TYPE_LABELS = {
    "daily": "Daily brief",
    "flash": "Flash report",
    "weekly": "Weekly brief",
    "monthly": "Monthly brief",
    "risk assessment": "Risk assessment",
    "forecast": "Forecast",
    "situation report": "Situation report",
    "proposal": "Proposal",
    "rfq": "RFQ",
    "other": "Other",
}
DOC_TYPE_ALIASES = {
    "daily": "daily",
    "daily brief": "daily",
    "flash": "flash",
    "flash report": "flash",
    "flash reports": "flash",
    "weekly": "weekly",
    "weekly brief": "weekly",
    "monthly": "monthly",
    "monthly brief": "monthly",
    "risk assessment": "risk assessment",
    "risk assessments": "risk assessment",
    "threat and risk assessment": "risk assessment",
    "country threat and risk assessment": "risk assessment",
    "tra": "risk assessment",
    "risk": "risk assessment",
    "ra": "risk assessment",
    "forecast": "forecast",
    "forecasts": "forecast",
    "situation report": "situation report",
    "situation reports": "situation report",
    "sitrep": "situation report",
    "sitreps": "situation report",
    "proposal": "proposal",
    "proposals": "proposal",
    "rfq": "rfq",
    "rfqs": "rfq",
    "request for quotation": "rfq",
    "other": "other",
}
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
REGION_ALIASES = {
    "mali": "Mali & Côte d'Ivoire",
    "mali & côte d'ivoire": "Mali & Côte d'Ivoire",
    "mali and cote d'ivoire": "Mali & Côte d'Ivoire",
    "mali & cote d'ivoire": "Mali & Côte d'Ivoire",
    "cuba": "Cuba",
    "lebanon": "Lebanon",
    "uganda": "Uganda",
    "ug": "Uganda",
    "kenya": "Kenya",
    "kenyan": "Kenya",
    "ke": "Kenya",
    "ethiopia": "Ethiopia",
    "et": "Ethiopia",
    "ethiopian": "Ethiopia",
    "cameroon": "Cameroon",
    "cm": "Cameroon",
    "cameroonian": "Cameroon",
    "cameroun": "Cameroon",
    "cotedivoire": "Ivory Coast",
    "ivory coast": "Ivory Coast",
    "ci": "Ivory Coast",
    "ivorian": "Ivory Coast",
    "senegal": "Senegal",
    "sn": "Senegal",
    "senegalese": "Senegal",
    "sénégal": "Senegal",
    "madagascar": "Madagascar",
    "mg": "Madagascar",
    "malagasy": "Madagascar",
    "egypt": "Egypt",
    "eg": "Egypt",
    "egyptian": "Egypt",
    "nigeria": "Nigeria",
    "ng": "Nigeria",
    "nigerian": "Nigeria",
    "benin": "Benin",
    "bj": "Benin",
    "beninese": "Benin",
    "bénin": "Benin",
    "rwanda": "Rwanda",
    "rw": "Rwanda",
    "rwandan": "Rwanda",
    "rwandese": "Rwanda",
    "ukraine": "Ukraine",
    "ukrainian": "Ukraine",
    "ua": "Ukraine",
    "ukr": "Ukraine",
    "iran": "Iran",
    "iranian": "Iran",
    "ir": "Iran",
    "irn": "Iran",
    "israel": "Israel",
    "israeli": "Israel",
    "il": "Israel",
    "isr": "Israel",
    "me": "Middle East",
    "ksa": "Saudi Arabia",
    "saudi": "Saudi Arabia",
    "dez": "Deir ez-Zor",
    "irq": "Iraq",
    "sdn": "Sudan",
}
REGION_RE = re.compile(r"^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9 &'’.,/-]{0,78}$")


class LibraryError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _text(value: object, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def normalize_doc_type(value: object) -> str | None:
    text = _text(value, 40).lower()
    if not text:
        return None
    return DOC_TYPE_ALIASES.get(text)


def normalize_region(value: object) -> str | None:
    text = _text(value, 80)
    if not text:
        return None
    known = portal_config.normalize_region(text)
    if known:
        return known
    alias = REGION_ALIASES.get(text.lower())
    if alias:
        return alias
    lookup = {item.lower(): item for item in portal_config.LIBRARY_REGIONS}
    known = lookup.get(text.lower())
    if known:
        return known
    if REGION_RE.match(text):
        return text
    return None


def normalize_date(value: object) -> str | None:
    text = _text(value, 32)
    if not text:
        return None
    if DATE_RE.match(text):
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return None
        return text
    for fmt in ("%d %b %Y", "%d %B %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def safe_filename(value: object, fallback: str) -> str:
    raw = str(value or "").replace("\\", "/").split("/")[-1]
    cleaned = re.sub(r"[^A-Za-z0-9._ ()-]+", "", raw).strip(" .")
    return (cleaned or fallback)[:MAX_FILENAME]


def file_suffix(filename: str) -> str:
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return suffix if suffix in CONTENT_TYPES else ""


def detect_kind(payload: bytes, filename: str) -> tuple[str, str]:
    suffix = file_suffix(filename)
    if payload.startswith(PDF_MAGIC):
        return "pdf", CONTENT_TYPES["pdf"]
    if payload.startswith(DOC_MAGIC):
        return "doc", CONTENT_TYPES["doc"]
    if payload.startswith(DOCX_MAGIC) and suffix == "docx":
        return "docx", CONTENT_TYPES["docx"]
    if payload.startswith(DOCX_MAGIC) and suffix == "xlsx":
        return "xlsx", CONTENT_TYPES["xlsx"]
    raise LibraryError("Upload a PDF, Word or Excel document (.pdf, .doc, .docx, .xlsx).")


def identity_key(
    *,
    tenant: str,
    doc_type: str,
    region: str,
    document_date: str,
    title: str,
    document_key: str = "",
    governorate: str = "",
) -> str:
    explicit = _text(document_key, 120).lower()
    if explicit:
        material = f"{tenant}|key|{explicit}"
    else:
        material = "|".join(
            [
                tenant,
                doc_type,
                region.lower(),
                document_date,
                title.lower(),
            ]
        )
        if governorate:
            material = f"{material}|{governorate.lower()}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def parse_metadata(raw: dict[str, Any] | None, *, tenant: str) -> dict[str, Any]:
    payload = raw if isinstance(raw, dict) else {}
    title = _text(payload.get("title"), MAX_TITLE)
    if not title:
        raise LibraryError("A document title is required.")
    region = normalize_region(payload.get("region"))
    if not region:
        raise LibraryError("A known region is required.")
    doc_type = normalize_doc_type(payload.get("doc_type") or payload.get("type") or payload.get("document_type"))
    if not doc_type:
        raise LibraryError("Document type must be daily, flash, weekly, monthly, risk assessment, forecast, situation report, proposal, rfq, or other.")
    document_date = normalize_date(payload.get("document_date") or payload.get("date") or payload.get("report_date"))
    if not document_date:
        raise LibraryError("Document date must be YYYY-MM-DD.")
    filename = safe_filename(payload.get("filename"), f"{title}.pdf")
    raw_governorate = payload.get("governorate")
    governorate = ""
    if raw_governorate not in (None, ""):
        governorate = syria_governorates.normalize_governorate(raw_governorate)
        if not governorate:
            raise LibraryError("Governorate must be one of Syria's 14 governorates.")
    return {
        "tenant": tenant,
        "title": title,
        "region": region,
        "doc_type": doc_type,
        "document_date": document_date,
        "client": _text(payload.get("client"), MAX_CLIENT),
        "note": _text(payload.get("note"), MAX_NOTE),
        "filename": filename,
        "document_key": _text(payload.get("document_key") or payload.get("key"), 120),
        "governorate": governorate,
    }


def public_document(document: dict[str, Any]) -> dict[str, Any]:
    document_id = document["id"]
    return {
        "id": document_id,
        "tenant": document["tenant"],
        "title": document["title"],
        "region": document["region"],
        "doc_type": document["doc_type"],
        "doc_type_label": DOC_TYPE_LABELS.get(document["doc_type"], document["doc_type"]),
        "document_date": document["document_date"],
        "client": document.get("client") or "",
        "note": document.get("note") or "",
        "filename": document["filename"],
        "content_type": document["content_type"],
        "size_bytes": document["size_bytes"],
        "created_at": document["created_at"],
        "updated_at": document["updated_at"],
        "governorate": document.get("governorate") or "",
        "routed_governorate": syria_governorates.document_governorate(document),
        "open_path": f"/api/v1/library/{document_id}/file",
        "download_path": f"/api/v1/library/{document_id}/file?download=1",
        "storage_only": True,
    }


def catalogue() -> dict[str, Any]:
    return {
        "regions": list(portal_config.LIBRARY_REGIONS),
        "doc_types": [
            {"id": item, "label": DOC_TYPE_LABELS[item]}
            for item in portal_config.LIBRARY_DOC_TYPES
        ],
        "max_bytes": portal_config.MAX_LIBRARY_BYTES,
        "direct_upload_bytes": portal_config.LIBRARY_DIRECT_UPLOAD_BYTES,
        "chunk_bytes": portal_config.LIBRARY_CHUNK_BYTES,
        "download_range_bytes": portal_config.LIBRARY_DOWNLOAD_RANGE_BYTES,
        "storage_only": True,
        "governorates": syria_governorates.catalogue(),
    }


def list_documents(
    tenant: str,
    *,
    region: str | None = None,
    doc_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    query: str | None = None,
    month: str | None = None,
    governorate: str | None = None,
    include_governorates: bool = False,
    limit: int = 5000,
    offset: int = 0,
) -> list[dict[str, Any]]:
    portal_store.refresh_from_blob()
    wanted_region = normalize_region(region) if region else None
    wanted_type = normalize_doc_type(doc_type) if doc_type else None
    wanted_governorate = syria_governorates.normalize_governorate(governorate) if governorate else ""
    if governorate and not wanted_governorate:
        return []
    documents = portal_store.list_library_documents(
        tenant=tenant,
        region=None,
        doc_type=None,
        date_from=normalize_date(date_from) if date_from else None,
        date_to=normalize_date(date_to) if date_to else None,
        query=_text(query, 120) or None,
        month=_text(month, 7) or None,
        governorate_match=wanted_governorate or None,
        exclude_tagged_governorates=not wanted_governorate and not include_governorates,
        limit=max(limit, 5000),
        offset=0,
    )
    matched = []
    for item in documents:
        item_region = normalize_region(item.get("region")) or _text(item.get("region"), 80)
        item_type = normalize_doc_type(item.get("doc_type")) or _text(item.get("doc_type"), 40).lower()
        resolved = syria_governorates.document_governorate(item)
        tagged = syria_governorates.normalize_governorate(item.get("governorate"))
        if wanted_governorate:
            if resolved != wanted_governorate:
                continue
        elif not include_governorates:
            if tagged or resolved:
                continue
        if wanted_region and item_region != wanted_region:
            if not (
                wanted_governorate
                and wanted_governorate == syria_governorates.DEZ_ID
                and item_region in {"Syria", "Deir ez-Zor"}
            ):
                continue
        if wanted_type and item_type != wanted_type:
            continue
        matched.append(item)
    start = max(0, int(offset))
    return [public_document(item) for item in matched[start : start + max(1, int(limit))]]


def _store_document(metadata: dict[str, Any], payload: bytes, created_by: str) -> dict[str, Any]:
    if not payload:
        raise LibraryError("A document file is required.")
    if len(payload) > portal_config.MAX_LIBRARY_BYTES:
        raise LibraryError("The document is larger than 32 MB.")
    suffix, content_type = detect_kind(payload, metadata["filename"])
    filename = metadata["filename"]
    if file_suffix(filename) != suffix:
        filename = f"{filename.rsplit('.', 1)[0] if '.' in filename else filename}.{suffix}"
    key = identity_key(
        tenant=metadata["tenant"],
        doc_type=metadata["doc_type"],
        region=metadata["region"],
        document_date=metadata["document_date"],
        title=metadata["title"],
        document_key=metadata.get("document_key") or "",
        governorate=metadata.get("governorate") or "",
    )
    existing = portal_store.get_library_document_by_identity(metadata["tenant"], key)
    document_id = existing["id"] if existing else uuid.uuid4().hex
    try:
        blob_path = portal_store.save_library_file(document_id, suffix, payload, content_type)
    except portal_store.PortalPersistError as exc:
        raise LibraryError(f"The document could not be stored: {exc}", 500) from exc
    stored = portal_store.upsert_library_document(
        {
            "id": document_id,
            "tenant": metadata["tenant"],
            "identity_key": key,
            "title": metadata["title"],
            "region": metadata["region"],
            "doc_type": metadata["doc_type"],
            "document_date": metadata["document_date"],
            "client": metadata.get("client") or "",
            "note": metadata.get("note") or "",
            "filename": filename,
            "content_type": content_type,
            "size_bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "blob_path": blob_path,
            "created_by": created_by,
            "governorate": metadata.get("governorate") or "",
        }
    )
    public = public_document(stored)
    public["replaced"] = bool(stored.get("replaced"))
    public["storage_only"] = True
    return public


def store_direct_upload(metadata: dict[str, Any], payload: bytes, created_by: str) -> dict[str, Any]:
    if len(payload) > portal_config.LIBRARY_DIRECT_UPLOAD_BYTES:
        raise LibraryError(
            "Direct uploads must be 4 MB or smaller. Use the chunked upload API for larger files.",
            413,
        )
    portal_store.refresh_from_blob(force=True)
    return _store_document(metadata, payload, created_by)


def start_chunked_upload(metadata: dict[str, Any], *, size_bytes: int, chunk_count: int) -> dict[str, Any]:
    if size_bytes <= 0:
        raise LibraryError("size_bytes is required for a chunked upload.")
    if size_bytes > portal_config.MAX_LIBRARY_BYTES:
        raise LibraryError("The document is larger than 32 MB.")
    expected = (size_bytes + portal_config.LIBRARY_CHUNK_BYTES - 1) // portal_config.LIBRARY_CHUNK_BYTES
    if chunk_count <= 0:
        chunk_count = expected
    if chunk_count != expected:
        raise LibraryError(f"chunk_count must be {expected} for a {size_bytes} byte file.")
    portal_store.refresh_from_blob(force=True)
    upload_id = uuid.uuid4().hex
    stored_meta = dict(metadata)
    stored_meta["size_bytes"] = size_bytes
    portal_store.save_library_upload(upload_id, metadata["tenant"], stored_meta, chunk_count)
    return {
        "ok": True,
        "storage_only": True,
        "upload_id": upload_id,
        "chunk_bytes": portal_config.LIBRARY_CHUNK_BYTES,
        "chunk_count": chunk_count,
        "max_bytes": portal_config.MAX_LIBRARY_BYTES,
    }


def store_chunk(upload_id: str, index: int, payload: bytes) -> dict[str, Any]:
    portal_store.refresh_from_blob(force=True)
    upload = portal_store.get_library_upload(upload_id)
    if upload is None:
        raise LibraryError("That upload session was not found.", 404)
    if index < 0 or index >= upload["chunk_count"]:
        raise LibraryError("Chunk index is out of range.")
    if not payload:
        raise LibraryError("Chunk body is empty.")
    if len(payload) > portal_config.LIBRARY_CHUNK_BYTES:
        raise LibraryError("Each chunk must be 3 MB or smaller.", 413)
    last_index = upload["chunk_count"] - 1
    expected_size = int(upload["payload"].get("size_bytes") or 0)
    if index < last_index and len(payload) != portal_config.LIBRARY_CHUNK_BYTES:
        raise LibraryError("Every chunk except the last must be exactly 3 MB.")
    if index == last_index and expected_size:
        expected_last = expected_size - (last_index * portal_config.LIBRARY_CHUNK_BYTES)
        if len(payload) != expected_last:
            raise LibraryError("The last chunk size does not match size_bytes.")
    portal_store.save_library_chunk(upload_id, index, payload)
    updated = portal_store.mark_library_chunk_received(upload_id, index)
    return {
        "ok": True,
        "storage_only": True,
        "upload_id": upload_id,
        "index": index,
        "received": (updated or {}).get("received") or [],
        "chunk_count": upload["chunk_count"],
    }


def complete_chunked_upload(upload_id: str, created_by: str) -> dict[str, Any]:
    portal_store.refresh_from_blob(force=True)
    upload = portal_store.get_library_upload(upload_id)
    if upload is None:
        raise LibraryError("That upload session was not found.", 404)
    missing = [index for index in range(upload["chunk_count"]) if index not in set(upload["received"])]
    if missing:
        raise LibraryError("The upload is missing one or more chunks.")
    parts: list[bytes] = []
    total = 0
    for index in range(upload["chunk_count"]):
        chunk = portal_store.read_library_chunk(upload_id, index)
        if not chunk:
            raise LibraryError("A stored chunk could not be read.", 500)
        parts.append(chunk)
        total += len(chunk)
        if total > portal_config.MAX_LIBRARY_BYTES:
            raise LibraryError("The document is larger than 32 MB.")
    expected_size = int(upload["payload"].get("size_bytes") or 0)
    if expected_size and total != expected_size:
        raise LibraryError("The assembled file size does not match size_bytes.")
    metadata = parse_metadata(upload["payload"], tenant=upload["tenant"])
    stored = _store_document(metadata, b"".join(parts), created_by)
    portal_store.delete_library_upload(upload_id, upload["chunk_count"])
    return stored


def get_document(document_id: str) -> dict[str, Any] | None:
    portal_store.refresh_from_blob()
    document = portal_store.get_library_document(document_id)
    return public_document(document) if document else None


def read_document_bytes(document_id: str) -> tuple[dict[str, Any], bytes] | None:
    portal_store.refresh_from_blob()
    document = portal_store.get_library_document(document_id)
    if document is None:
        return None
    payload = portal_store.read_library_file(document)
    if payload is None:
        return None
    return document, payload
