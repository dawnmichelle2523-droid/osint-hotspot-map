"""Shared publish, sign-off, and notification workflow for the client portal."""

from __future__ import annotations

import base64
import ipaddress
import json
import re
import socket
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import requests

import portal_config
import portal_mail
import portal_store

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class PortalError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _clean_headlines(value: Any) -> list[str]:
    if isinstance(value, str):
        items = [part.strip() for part in value.split("\n")]
    elif isinstance(value, (list, tuple)):
        items = [str(part).strip() for part in value]
    else:
        items = []
    headlines = [item for item in items if item][: portal_config.MAX_HEADLINES]
    if len(headlines) < 1:
        raise PortalError("Provide at least one headline.")
    while len(headlines) < 3:
        headlines.append("")
    return headlines[:3]


def _clean_date(value: str | None) -> str:
    text = (value or "").strip()
    if not text:
        return datetime.utcnow().strftime("%Y-%m-%d")
    if DATE_RE.match(text):
        return text
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise PortalError("report_date must be YYYY-MM-DD.")


def _safe_filename(value: str | None, fallback: str = "report.pdf") -> str:
    name = (value or fallback).strip().replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip(".-") or fallback
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    return name[:120]


def _host_is_public(hostname: str) -> bool:
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise PortalError("The PDF URL host could not be resolved.") from exc
    for info in infos:
        address = info[4][0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return False
    return True


def fetch_pdf_url(url: str) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise PortalError("pdf_url must be an https URL.")
    if not _host_is_public(parsed.hostname):
        raise PortalError("pdf_url must point at a public host.")
    try:
        response = requests.get(url, timeout=25, stream=True, allow_redirects=False)
    except requests.RequestException as exc:
        raise PortalError("The PDF URL could not be downloaded.") from exc
    if response.status_code != 200:
        raise PortalError("The PDF URL did not return a file.")
    chunks = []
    total = 0
    for chunk in response.iter_content(64 * 1024):
        if not chunk:
            continue
        total += len(chunk)
        if total > portal_config.MAX_PDF_BYTES:
            raise PortalError("The PDF is larger than 15 MB.")
        chunks.append(chunk)
    payload = b"".join(chunks)
    if not payload.startswith(portal_store.PDF_MAGIC):
        raise PortalError("The downloaded file is not a PDF.")
    return payload


def decode_pdf_base64(value: str) -> bytes:
    text = (value or "").strip()
    if "," in text and text.lower().startswith("data:"):
        text = text.split(",", 1)[1]
    try:
        payload = base64.b64decode(text, validate=False)
    except Exception as exc:
        raise PortalError("pdf_base64 is not valid base64.") from exc
    if not payload.startswith(portal_store.PDF_MAGIC):
        raise PortalError("pdf_base64 is not a PDF.")
    if len(payload) > portal_config.MAX_PDF_BYTES:
        raise PortalError("The PDF is larger than 15 MB.")
    return payload


def load_pdf_bytes(
    *,
    pdf_bytes: bytes | None = None,
    pdf_base64: str | None = None,
    pdf_url: str | None = None,
) -> bytes:
    if pdf_bytes:
        if not pdf_bytes.startswith(portal_store.PDF_MAGIC):
            raise PortalError("The uploaded file is not a PDF.")
        if len(pdf_bytes) > portal_config.MAX_PDF_BYTES:
            raise PortalError("The PDF is larger than 15 MB.")
        return pdf_bytes
    if pdf_base64:
        return decode_pdf_base64(pdf_base64)
    if pdf_url:
        return fetch_pdf_url(pdf_url)
    raise PortalError("Provide a PDF file, pdf_base64, or pdf_url.")


BRIEFING_META_KEYS = (
    "risk_rating",
    "rating_badges",
    "window_label",
    "kpis",
    "movement",
    "watch_72h",
    "access",
    "quick_context",
    "summary",
    "cover_image_mime",
)


def _maybe_json(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text or text[0] not in "[{":
        return value
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return value


def _clean_text(value: Any, limit: int = 400) -> str:
    return " ".join(str(value or "").split())[:limit]


def _clean_rating_badges(value: Any) -> list[Any]:
    raw = _maybe_json(value)
    if isinstance(raw, str):
        raw = [part.strip() for part in raw.split(",") if part.strip()]
    if not isinstance(raw, list):
        return []
    badges: list[Any] = []
    for item in raw[:8]:
        if isinstance(item, dict):
            label = _clean_text(item.get("label") or item.get("name"), 40)
            if not label:
                continue
            badge = {"label": label}
            for key in ("bg", "border", "color", "background"):
                text = _clean_text(item.get(key), 20)
                if text:
                    badge["bg" if key == "background" else key] = text
            badges.append(badge)
        else:
            label = _clean_text(item, 40)
            if label:
                badges.append(label)
    return badges


def _clean_kpis(value: Any) -> list[dict[str, str]]:
    raw = _maybe_json(value)
    if isinstance(raw, dict):
        raw = [{"label": key, "value": item} for key, item in raw.items()]
    if not isinstance(raw, list):
        return []
    items = []
    for item in raw[:4]:
        if isinstance(item, dict):
            label = _clean_text(item.get("label") or item.get("name"), 80)
            count = _clean_text(item.get("value") or item.get("count"), 40)
            if not label and not count:
                continue
            cleaned = {"value": count, "label": label}
            for key in ("color", "label_color"):
                text = _clean_text(item.get(key), 20)
                if text:
                    cleaned[key] = text
            items.append(cleaned)
        else:
            count = _clean_text(item, 40)
            if count:
                items.append({"value": count, "label": ""})
    return items


def clean_briefing_meta(metadata: dict[str, Any]) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    risk_rating = _clean_text(metadata.get("risk_rating"), 40)
    if risk_rating:
        meta["risk_rating"] = risk_rating
    badges = _clean_rating_badges(metadata.get("rating_badges"))
    if badges:
        meta["rating_badges"] = badges
    window_label = _clean_text(metadata.get("window_label"), 120)
    if window_label:
        meta["window_label"] = window_label
    kpis = _clean_kpis(metadata.get("kpis"))
    if kpis:
        meta["kpis"] = kpis
    for key in ("movement", "watch_72h", "access"):
        text = _clean_text(metadata.get(key), 500)
        if text:
            meta[key] = text
    for key in ("quick_context", "summary"):
        text = _clean_text(metadata.get(key), 600)
        if text:
            meta[key] = text
    return meta


def decode_cover_image(metadata: dict[str, Any]) -> tuple[bytes, str] | None:
    raw = metadata.get("cover_image_base64")
    if raw in (None, ""):
        return None
    decoded = portal_mail.decode_cover_image(raw, metadata.get("cover_image_mime"))
    if decoded is None:
        raise PortalError("cover_image_base64 must be a JPEG or PNG image.")
    payload, mime = decoded
    if len(payload) > portal_config.MAX_COVER_BYTES:
        raise PortalError("The cover image is larger than 4 MB.")
    declared = str(metadata.get("cover_image_mime") or "").strip().lower()
    if declared in {"image/jpg"}:
        declared = "image/jpeg"
    if declared and declared not in {"image/jpeg", "image/png"}:
        raise PortalError("cover_image_mime must be image/jpeg or image/png.")
    if declared and declared != mime:
        raise PortalError("cover_image_mime does not match the uploaded image.")
    return payload, mime


def resolve_report_cover(
    metadata: dict[str, Any],
    pdf_bytes: bytes,
) -> tuple[bytes, str] | None:
    provided = decode_cover_image(metadata)
    if provided:
        return provided
    return portal_mail.render_pdf_cover(pdf_bytes)


def public_report(report: dict[str, Any], request_origin: str = "") -> dict[str, Any]:
    tenant = report.get("tenant") or portal_config.DEFAULT_TENANT
    payload = {
        "id": report["id"],
        "tenant": tenant,
        "title": report["title"],
        "region": report["region"],
        "tier": report["tier"],
        "report_date": report["report_date"],
        "headlines": report.get("headlines") or [],
        "filename": report.get("filename"),
        "status": report.get("status"),
        "created_at": report.get("created_at"),
        "published_at": report.get("published_at"),
        "view_url": f"/portal/reports/{report['id']}/pdf",
        "download_url": f"/portal/reports/{report['id']}/pdf?download=1",
        "portal_url": portal_config.portal_link(tenant, request_origin),
    }
    for key in BRIEFING_META_KEYS:
        if report.get(key) not in (None, "", [], {}):
            payload[key] = report[key]
    return payload


def notify_report(report: dict[str, Any], request_origin: str = "", http_post=None) -> dict[str, Any]:
    tenant = dict(portal_config.get_tenant(report["tenant"]) or portal_config.get_tenant("emerald") or {})
    matches = portal_store.matching_subscribers(report["tenant"], report["region"], report["tier"])
    recipients = [item["email"] for item in matches]
    recipient_names = {item["email"]: item.get("name") or "" for item in matches}
    pdf_bytes = portal_store.read_pdf(report["id"])
    report_for_mail = dict(report)
    stored_cover = portal_store.read_cover(report["id"], str(report.get("cover_image_mime") or ""))
    if stored_cover:
        cover_bytes, cover_mime = stored_cover
        report_for_mail["cover_image_base64"] = base64.b64encode(cover_bytes).decode("ascii")
        report_for_mail["cover_image_mime"] = cover_mime
    payload = portal_mail.build_alert_email(
        tenant=tenant,
        report=report_for_mail,
        portal_url=portal_config.portal_link(report["tenant"], request_origin),
        pdf_bytes=pdf_bytes,
    )
    result = portal_mail.send_alert(
        recipients=recipients,
        payload=payload,
        http_post=http_post,
        recipient_names=recipient_names,
    )
    status = "dry_run" if result.get("dry_run") else ("sent" if result.get("ok") else "failed")
    bcc = ", ".join(payload.get("bcc") or [])
    reply_to = str(payload.get("reply_to") or "")
    envelope = []
    if bcc:
        envelope.append(f"bcc={bcc}")
    if reply_to:
        envelope.append(f"reply_to={reply_to}")
    envelope_detail = "; ".join(envelope)
    if not recipients:
        portal_store.add_delivery_log(
            tenant=report["tenant"],
            report_id=report["id"],
            recipient="(none)",
            status="skipped",
            detail=("No matching subscribers. " + envelope_detail).strip(),
        )
    for email in recipients:
        detail_parts = [payload.get("subject") or ""]
        if envelope_detail:
            detail_parts.append(envelope_detail)
        if result.get("errors"):
            detail_parts.append("; ".join(result.get("errors") or []))
        portal_store.add_delivery_log(
            tenant=report["tenant"],
            report_id=report["id"],
            recipient=email,
            status=status,
            detail=" | ".join(part for part in detail_parts if part),
        )
    if bcc:
        portal_store.add_delivery_log(
            tenant=report["tenant"],
            report_id=report["id"],
            recipient=bcc,
            status=status if recipients else "skipped",
            detail=("BCC copy. " + (payload.get("subject") or "")).strip(),
        )
    result["payload"] = payload
    return result


def publish_report(
    metadata: dict[str, Any],
    *,
    pdf_bytes: bytes | None = None,
    created_by: str = "",
    request_origin: str = "",
    http_post=None,
) -> dict[str, Any]:
    tenant_slug = (metadata.get("tenant") or portal_config.DEFAULT_TENANT).strip().lower()
    tenant = portal_config.get_tenant(tenant_slug)
    if tenant is None:
        raise PortalError("Unknown tenant.")
    region = portal_config.normalize_region(metadata.get("region"))
    if region is None:
        raise PortalError("region must be one of: " + ", ".join(portal_config.REGIONS))
    tier = portal_config.normalize_tier(metadata.get("tier"))
    if tier is None:
        raise PortalError("tier must be one of: " + ", ".join(portal_config.TIERS))
    title = " ".join(str(metadata.get("title") or "").split())
    if not title:
        raise PortalError("title is required.")
    status = portal_config.normalize_status(metadata.get("status"), default="draft")
    if status not in {"draft", "published"}:
        status = "draft"
    notify = metadata.get("notify_subscribers")
    if isinstance(notify, str):
        notify = notify.strip().lower() in {"1", "true", "yes", "on"}
    else:
        notify = bool(notify)
    pdf = load_pdf_bytes(
        pdf_bytes=pdf_bytes,
        pdf_base64=metadata.get("pdf_base64"),
        pdf_url=metadata.get("pdf_url"),
    )
    briefing_meta = clean_briefing_meta(metadata)
    cover = resolve_report_cover(metadata, pdf)
    cover_bytes = cover[0] if cover else None
    cover_mime = cover[1] if cover else ""
    if cover_mime:
        briefing_meta["cover_image_mime"] = cover_mime
    report = portal_store.create_report(
        {
            "tenant": tenant_slug,
            "title": title[:240],
            "region": region,
            "tier": tier,
            "report_date": _clean_date(metadata.get("report_date")),
            "headlines": _clean_headlines(metadata.get("headlines")),
            "filename": _safe_filename(metadata.get("filename"), f"{title}.pdf"),
            "status": status,
            "notify_subscribers": notify,
            "created_by": created_by,
            "briefing_meta": briefing_meta,
        },
        pdf,
        cover_bytes=cover_bytes,
        cover_mime=cover_mime,
    )
    delivery = {"delivered": 0, "attempted": 0, "dry_run": True, "ok": True}
    if report["status"] == "published" and notify:
        delivery = notify_report(report, request_origin=request_origin, http_post=http_post)
    public = public_report(report, request_origin)
    public["email_delivery_count"] = int(delivery.get("delivered") or 0)
    public["email_attempted"] = int(delivery.get("attempted") or 0)
    public["email_dry_run"] = bool(delivery.get("dry_run"))
    return public


def approve_and_publish(
    report_id: str,
    *,
    notify_subscribers: bool = True,
    request_origin: str = "",
    http_post=None,
) -> dict[str, Any]:
    report = portal_store.get_report(report_id)
    if report is None:
        raise PortalError("Report not found.", 404)
    updated = portal_store.set_report_status(report_id, "published", notify_subscribers=notify_subscribers)
    assert updated is not None
    delivery = {"delivered": 0, "attempted": 0, "dry_run": True, "ok": True}
    if notify_subscribers:
        delivery = notify_report(updated, request_origin=request_origin, http_post=http_post)
    public = public_report(updated, request_origin)
    public["email_delivery_count"] = int(delivery.get("delivered") or 0)
    public["email_attempted"] = int(delivery.get("attempted") or 0)
    public["email_dry_run"] = bool(delivery.get("dry_run"))
    return public


def hold_report(report_id: str) -> dict[str, Any]:
    report = portal_store.get_report(report_id)
    if report is None:
        raise PortalError("Report not found.", 404)
    updated = portal_store.set_report_status(report_id, "held", notify_subscribers=False)
    assert updated is not None
    return public_report(updated)
