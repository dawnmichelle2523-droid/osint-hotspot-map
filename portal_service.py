"""Shared publish, sign-off, and notification workflow for the client portal."""

from __future__ import annotations

import base64
import ipaddress
import json
import re
import socket
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import requests

import portal_config
import portal_mail
import portal_records
import portal_store

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
UK_TZ = ZoneInfo("Europe/London")
DAMASCUS_TZ = ZoneInfo("Asia/Damascus")
SYRIA_REGIONS = frozenset({"Syria", "Deir ez-Zor"})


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
    "from_name",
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
    from_name = portal_config.clean_from_name(metadata.get("fromName") or metadata.get("from_name"))
    if from_name:
        meta["from_name"] = from_name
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


def _normalise_delivery_status(value: str | None) -> str:
    text = str(value or "").strip().lower()
    if text in {"sent", "delivered", "ok"}:
        return "sent"
    if text in {"failed", "error", "bounced"}:
        return "failed"
    if text in {"pending", "dry_run", "queued"}:
        return "pending"
    if text in {"skipped", "none"}:
        return "skipped"
    return text or "pending"


def _outcome_for_email(result: dict[str, Any], email: str) -> dict[str, Any]:
    key = str(email or "").strip().lower()
    for item in result.get("results") or []:
        if str(item.get("email") or "").strip().lower() == key:
            return item
    if result.get("dry_run"):
        return {"email": key, "status": "pending", "resend_id": "", "error": "RESEND_API_KEY is unset"}
    if result.get("ok"):
        return {"email": key, "status": "sent", "resend_id": "", "error": ""}
    return {"email": key, "status": "failed", "resend_id": "", "error": "; ".join(result.get("errors") or [])}


def persist_report_dispatch(report: dict[str, Any]) -> dict[str, Any]:
    logs = portal_store.list_delivery_logs(report_id=report["id"], limit=2000)
    record = {
        "report_id": report["id"],
        "tenant": report.get("tenant"),
        "title": report.get("title"),
        "region": report.get("region"),
        "tier": report.get("tier"),
        "report_date": report.get("report_date"),
        "status": report.get("status"),
        "published_at": report.get("published_at"),
        "updated_at": portal_store.utc_now(),
        "deliveries": [
            {
                "recipient": item.get("recipient"),
                "recipient_name": item.get("recipient_name") or "",
                "status": _normalise_delivery_status(item.get("status")),
                "resend_id": item.get("resend_id") or "",
                "detail": item.get("detail") or "",
                "created_at": item.get("created_at"),
            }
            for item in reversed(logs)
        ],
    }
    portal_store.persist_dispatch(report["id"], record)
    return record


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
    for item in matches:
        email = item["email"]
        outcome = _outcome_for_email(result, email)
        status = _normalise_delivery_status(outcome.get("status"))
        detail_parts = [payload.get("subject") or ""]
        if envelope_detail:
            detail_parts.append(envelope_detail)
        if outcome.get("error"):
            detail_parts.append(str(outcome.get("error")))
        portal_store.add_delivery_log(
            tenant=report["tenant"],
            report_id=report["id"],
            recipient=email,
            recipient_name=item.get("name") or "",
            status=status,
            resend_id=str(outcome.get("resend_id") or ""),
            detail=" | ".join(part for part in detail_parts if part),
        )
    if bcc:
        bcc_status = "skipped"
        bcc_resend = ""
        if recipients:
            statuses = [_normalise_delivery_status(item.get("status")) for item in (result.get("results") or [])]
            if result.get("dry_run"):
                bcc_status = "pending"
            elif statuses and all(status == "sent" for status in statuses):
                bcc_status = "sent"
            elif any(status == "failed" for status in statuses) and not any(status == "sent" for status in statuses):
                bcc_status = "failed"
            elif any(status == "sent" for status in statuses):
                bcc_status = "sent"
            else:
                bcc_status = "pending"
            for item in result.get("results") or []:
                if item.get("resend_id"):
                    bcc_resend = str(item.get("resend_id"))
                    break
        portal_store.add_delivery_log(
            tenant=report["tenant"],
            report_id=report["id"],
            recipient=bcc,
            recipient_name="BCC",
            status=bcc_status,
            resend_id=bcc_resend,
            detail=("BCC copy. " + (payload.get("subject") or "")).strip(),
        )
    persist_report_dispatch(report)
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
    persist_report_dispatch(report)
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
    else:
        persist_report_dispatch(updated)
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
    persist_report_dispatch(updated)
    return public_report(updated)


def parse_utc(value: str | None) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            return datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def format_uk_time(value: str | None) -> str:
    parsed = parse_utc(value)
    if parsed is None:
        return ""
    local = parsed.astimezone(UK_TZ)
    zone = local.tzname() or "GMT"
    return local.strftime(f"%d %b %Y, %H:%M {zone}")


def format_damascus_time(value: str | None) -> str:
    parsed = parse_utc(value)
    if parsed is None:
        return ""
    local = parsed.astimezone(DAMASCUS_TZ)
    return local.strftime("%d %b %Y, %H:%M Damascus")


def uk_today() -> str:
    return datetime.now(UK_TZ).strftime("%Y-%m-%d")


def _uk_date(value: str | None) -> str:
    parsed = parse_utc(value)
    if parsed is None:
        text = str(value or "").strip()
        return text[:10] if DATE_RE.match(text[:10] or "") else ""
    return parsed.astimezone(UK_TZ).strftime("%Y-%m-%d")


def _is_syria_region(region: str | None) -> bool:
    return str(region or "") in SYRIA_REGIONS


def _report_dispatch_status(report: dict[str, Any], deliveries: list[dict[str, Any]]) -> str:
    if report.get("status") != "published":
        return "unpublished"
    statuses = [_normalise_delivery_status(item.get("status")) for item in deliveries]
    if any(status == "failed" for status in statuses):
        return "failed"
    if any(status == "pending" for status in statuses) and not any(status == "sent" for status in statuses):
        return "pending"
    if any(status == "sent" for status in statuses):
        return "sent"
    return "published"


def _public_delivery(item: dict[str, Any], region: str | None) -> dict[str, Any]:
    created = item.get("created_at") or ""
    payload = {
        "name": item.get("recipient_name") or "",
        "email": item.get("recipient") or "",
        "status": _normalise_delivery_status(item.get("status")),
        "resend_id": item.get("resend_id") or "",
        "timestamp": created,
        "timestamp_uk": format_uk_time(created),
        "detail": item.get("detail") or "",
    }
    if _is_syria_region(region):
        payload["timestamp_damascus"] = format_damascus_time(created)
    return payload


def dispatch_dashboard(tenant: str = "emerald", request_origin: str = "") -> dict[str, Any]:
    reports = portal_store.list_reports(tenant=tenant, include_unpublished=True, limit=500)
    logs_by_report = portal_store.list_delivery_logs_for_reports([item["id"] for item in reports])
    subscribers = portal_store.list_subscribers(tenant)
    today = uk_today()
    week_start = (datetime.now(UK_TZ) - timedelta(days=6)).strftime("%Y-%m-%d")
    report_rows = []
    emails_sent_today = 0
    emails_failed_today = 0
    emails_pending_today = 0
    sent_total = 0
    failed_total = 0
    reports_today = 0

    for report in reports:
        public = public_report(report, request_origin)
        deliveries = [_public_delivery(item, report.get("region")) for item in logs_by_report.get(report["id"], [])]
        published_at = report.get("published_at") or ""
        created_at = report.get("created_at") or ""
        stamp = published_at or created_at
        uk_day = _uk_date(stamp) or str(report.get("report_date") or "")
        if uk_day == today or str(report.get("report_date") or "") == today:
            reports_today += 1
        for item in deliveries:
            status = item["status"]
            if status == "sent":
                sent_total += 1
            elif status == "failed":
                failed_total += 1
            day = _uk_date(item.get("timestamp"))
            if day == today:
                if status == "sent":
                    emails_sent_today += 1
                elif status == "failed":
                    emails_failed_today += 1
                elif status == "pending":
                    emails_pending_today += 1
        row = {
            **public,
            "risk_rating": report.get("risk_rating") or "",
            "created_at_uk": format_uk_time(created_at),
            "published_at_uk": format_uk_time(published_at),
            "pdf_url": public.get("view_url"),
            "dispatch_status": _report_dispatch_status(report, deliveries),
            "uk_day": uk_day,
            "in_last_7_days": bool(uk_day and uk_day >= week_start),
            "is_today": uk_day == today or str(report.get("report_date") or "") == today,
            "deliveries": deliveries,
            "delivery_counts": {
                "sent": sum(1 for item in deliveries if item["status"] == "sent"),
                "failed": sum(1 for item in deliveries if item["status"] == "failed"),
                "pending": sum(1 for item in deliveries if item["status"] == "pending"),
                "skipped": sum(1 for item in deliveries if item["status"] == "skipped"),
            },
        }
        if _is_syria_region(report.get("region")):
            row["published_at_damascus"] = format_damascus_time(published_at or created_at)
            row["created_at_damascus"] = format_damascus_time(created_at)
        report_rows.append(row)

    active_subscribers = [item for item in subscribers if item.get("active")]
    attempted = sent_total + failed_total
    delivery_rate = round((sent_total / attempted) * 100, 1) if attempted else 100.0
    distribution = []
    for region in portal_config.REGIONS:
        region_entry = {"region": region, "tiers": []}
        for tier in portal_config.TIERS:
            matches = []
            for item in active_subscribers:
                regions = item.get("regions") or []
                tiers = item.get("tiers") or []
                region_ok = not regions or region in regions
                tier_ok = not tiers or tier in tiers
                if region_ok and tier_ok:
                    matches.append(
                        {
                            "id": item.get("id"),
                            "name": item.get("name") or "",
                            "email": item.get("email") or "",
                            "regions": regions,
                            "tiers": tiers,
                        }
                    )
            region_entry["tiers"].append({"tier": tier, "subscribers": matches, "count": len(matches)})
        distribution.append(region_entry)

    records = portal_records.display_payload(tenant)
    recorded = records.get("summary") or {}
    recorded_items_today = int(recorded.get("sent_items_today") or 0)
    recorded_recipient_sends_today = int(recorded.get("recipient_sends_today") or 0)
    recorded_items = int(recorded.get("sent_items") or 0)
    recorded_lists = int(recorded.get("distribution_lists") or 0)
    recorded_members = int(recorded.get("list_members") or 0)
    refreshed_at = portal_store.utc_now()
    return {
        "ok": True,
        "tenant": tenant,
        "refreshed_at": refreshed_at,
        "refreshed_at_uk": format_uk_time(refreshed_at),
        "today": today,
        "kpis": {
            "reports_today": reports_today + recorded_items_today,
            "portal_reports_today": reports_today,
            "emails_sent_today": emails_sent_today + recorded_recipient_sends_today,
            "portal_emails_sent_today": emails_sent_today,
            "emails_failed_today": emails_failed_today,
            "emails_pending_today": emails_pending_today,
            "active_subscribers": len(active_subscribers),
            "recorded_list_members": recorded_members,
            "recorded_sent_items": recorded_items,
            "recorded_sends": int(recorded.get("sends") or 0),
            "recorded_lists": recorded_lists,
            "headline_subscribers": len(active_subscribers) + recorded_members,
            "delivery_rate": delivery_rate,
            "failed": failed_total,
            "sent": sent_total,
        },
        "records": records,
        "regions": list(portal_config.REGIONS),
        "tiers": list(portal_config.TIERS),
        "reports": report_rows,
        "subscribers": [
            {
                "id": item.get("id"),
                "name": item.get("name") or "",
                "email": item.get("email") or "",
                "regions": item.get("regions") or [],
                "tiers": item.get("tiers") or [],
                "active": bool(item.get("active")),
            }
            for item in subscribers
        ],
        "distribution": distribution,
    }
