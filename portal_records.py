"""Display-only records for sends and lists that happen outside the portal.

These records are stored for admin screens. Writing or reading them never
sends email, creates portal subscribers or reports, or feeds a mailing or
publishing path.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import portal_config
import portal_store

UK = ZoneInfo("Europe/London")
MAX_ITEMS = 80
MAX_SENDS = 40
MAX_RECIPIENTS = 80
MAX_TEXT = 600
MAX_LABEL = 160
MAX_EMAIL = 200


class RecordsError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _text(value: object, limit: int = MAX_TEXT) -> str:
    return " ".join(str(value or "").split())[:limit]


def parse_stamp(value: object) -> datetime | None:
    text = _text(value, 40)
    if not text:
        return None
    raw = text.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def format_uk(moment: datetime | None) -> str:
    if moment is None:
        return ""
    return moment.astimezone(UK).strftime("%d %b %Y, %H:%M UK")


def uk_today() -> str:
    return datetime.now(UK).strftime("%Y-%m-%d")


def uk_date(value: object) -> str:
    moment = parse_stamp(value)
    if moment is None:
        text = _text(value, 40)
        return text[:10] if len(text) >= 10 else ""
    return moment.astimezone(UK).strftime("%Y-%m-%d")


def empty_records() -> dict[str, Any]:
    return {
        "tenant": "",
        "sent_items": [],
        "distribution_lists": [],
        "updated_at": "",
        "record_only": True,
    }


def _recipient(item: object) -> dict[str, str] | None:
    if isinstance(item, str):
        text = _text(item, MAX_EMAIL)
        if not text:
            return None
        if "@" in text and " " not in text:
            return {"name": "", "email": text, "organisation": "", "note": ""}
        return {"name": text, "email": "", "organisation": "", "note": ""}
    if not isinstance(item, dict):
        return None
    name = _text(item.get("name"), MAX_LABEL)
    email = _text(item.get("email"), MAX_EMAIL)
    organisation = _text(item.get("organisation") or item.get("organization"), MAX_LABEL)
    note = _text(item.get("note"), 400)
    if not name and not email and not organisation:
        return None
    return {
        "name": name,
        "email": email,
        "organisation": organisation,
        "note": note,
    }


def _recipient_list(raw: object) -> list[dict[str, str]]:
    if raw is None or raw == "":
        return []
    if isinstance(raw, (str, dict)):
        cleaned = _recipient(raw)
        return [cleaned] if cleaned else []
    if not isinstance(raw, list):
        raise RecordsError("Recipient fields must be a list, object, or string.")
    rows: list[dict[str, str]] = []
    for item in raw[:MAX_RECIPIENTS]:
        cleaned = _recipient(item)
        if cleaned:
            rows.append(cleaned)
    return rows


def _clean_send(item: object) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    sent_at_raw = item.get("sent_at")
    moment = parse_stamp(sent_at_raw)
    sent_at = moment.strftime("%Y-%m-%dT%H:%M:%SZ") if moment else _text(sent_at_raw, 40)
    to_list = _recipient_list(item.get("to"))
    cc_list = _recipient_list(item.get("cc"))
    bcc_list = _recipient_list(item.get("bcc"))
    if not sent_at and not to_list and not cc_list and not bcc_list:
        return None
    return {
        "sent_at": sent_at,
        "sent_at_uk": format_uk(moment) if moment else "",
        "uk_day": uk_date(sent_at) if sent_at else "",
        "to": to_list,
        "cc": cc_list,
        "bcc": bcc_list,
    }


def _clean_sent_item(item: object) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    name = _text(item.get("item") or item.get("name") or item.get("title"), MAX_LABEL)
    document = _text(item.get("document"), MAX_LABEL)
    region = _text(item.get("region"), MAX_LABEL)
    tier = _text(item.get("tier"), MAX_LABEL)
    sender = _text(item.get("sender"), MAX_LABEL)
    subject = _text(item.get("subject"), MAX_TEXT)
    note = _text(item.get("note"), MAX_TEXT)
    raw_sends = item.get("sends")
    if raw_sends is None:
        sends: list[dict[str, Any]] = []
    elif not isinstance(raw_sends, list):
        raise RecordsError("'sends' must be a JSON array.")
    else:
        sends = []
        for send in raw_sends[:MAX_SENDS]:
            cleaned = _clean_send(send)
            if cleaned:
                sends.append(cleaned)
    if not any((name, document, region, tier, sender, subject, note, sends)):
        return None
    latest = sends[0] if sends else None
    if sends:
        dated = [row for row in sends if row.get("sent_at")]
        if dated:
            latest = max(dated, key=lambda row: row.get("sent_at") or "")
    return {
        "item": name,
        "document": document,
        "region": region,
        "tier": tier,
        "sender": sender,
        "subject": subject,
        "note": note,
        "sends": sends,
        "latest_sent_at": (latest or {}).get("sent_at") or "",
        "latest_sent_at_uk": (latest or {}).get("sent_at_uk") or "",
        "record_only": True,
    }


def _clean_distribution_list(item: object) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    name = _text(item.get("list") or item.get("name"), MAX_LABEL)
    status = _text(item.get("status"), 40)
    rule = _text(item.get("rule"), MAX_TEXT)
    sender = _text(item.get("sender"), MAX_LABEL)
    to_list = _recipient_list(item.get("to"))
    cc_list = _recipient_list(item.get("cc"))
    bcc_list = _recipient_list(item.get("bcc"))
    if not any((name, status, rule, sender, to_list, cc_list, bcc_list)):
        return None
    return {
        "list": name,
        "status": status,
        "rule": rule,
        "sender": sender,
        "to": to_list,
        "cc": cc_list,
        "bcc": bcc_list,
        "record_only": True,
    }


def _clean_collection(raw: object, cleaner, field: str) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise RecordsError(f"'{field}' must be a JSON array.")
    rows: list[dict[str, Any]] = []
    for item in raw[:MAX_ITEMS]:
        cleaned = cleaner(item)
        if cleaned:
            rows.append(cleaned)
    return rows


def clean_payload(payload: dict[str, Any], tenant: str = "emerald") -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise RecordsError("The records body must be a JSON object.")
    slug = (tenant or payload.get("tenant") or "emerald").strip().lower() or "emerald"
    if portal_config.get_tenant(slug) is None:
        raise RecordsError("Unknown tenant.")
    if "sent_items" not in payload and "distribution_lists" not in payload:
        raise RecordsError("Provide sent_items, distribution_lists, or both.")
    return {
        "tenant": slug,
        "sent_items": _clean_collection(payload.get("sent_items"), _clean_sent_item, "sent_items"),
        "distribution_lists": _clean_collection(
            payload.get("distribution_lists"), _clean_distribution_list, "distribution_lists"
        ),
        "record_only": True,
    }


def replace_records(payload: dict[str, Any], tenant: str = "emerald") -> dict[str, Any]:
    cleaned = clean_payload(payload, tenant)
    return portal_store.save_portal_records(cleaned["tenant"], cleaned)


def get_records(tenant: str = "emerald") -> dict[str, Any]:
    slug = (tenant or "emerald").strip().lower() or "emerald"
    stored = portal_store.get_portal_records(slug)
    if not stored:
        empty = empty_records()
        empty["tenant"] = slug
        return empty
    payload = dict(stored)
    payload["tenant"] = slug
    payload["record_only"] = True
    payload.setdefault("sent_items", [])
    payload.setdefault("distribution_lists", [])
    return payload


def _unique_emails(records: dict[str, Any]) -> set[str]:
    emails: set[str] = set()
    for item in records.get("distribution_lists") or []:
        for field in ("to", "cc", "bcc"):
            for person in item.get(field) or []:
                email = _text((person or {}).get("email"), MAX_EMAIL).lower()
                if email:
                    emails.add(email)
    return emails


def summary(records: dict[str, Any] | None = None, tenant: str = "emerald") -> dict[str, Any]:
    payload = records if records is not None else get_records(tenant)
    today = uk_today()
    sent_items = payload.get("sent_items") or []
    lists = payload.get("distribution_lists") or []
    items_today = 0
    sends_today = 0
    recipient_sends_today = 0
    send_count = 0
    recipient_sends = 0
    for item in sent_items:
        item_today = False
        for send in item.get("sends") or []:
            send_count += 1
            recipients = len(send.get("to") or []) + len(send.get("cc") or []) + len(send.get("bcc") or [])
            recipient_sends += recipients
            day = send.get("uk_day") or uk_date(send.get("sent_at"))
            if day == today:
                sends_today += 1
                recipient_sends_today += recipients
                item_today = True
        if item_today:
            items_today += 1
    members = _unique_emails(payload)
    return {
        "record_only": True,
        "sent_items": len(sent_items),
        "distribution_lists": len(lists),
        "sends": send_count,
        "recipient_sends": recipient_sends,
        "sent_items_today": items_today,
        "sends_today": sends_today,
        "recipient_sends_today": recipient_sends_today,
        "list_members": len(members),
        "updated_at": payload.get("updated_at") or "",
    }


def display_payload(tenant: str = "emerald") -> dict[str, Any]:
    records = get_records(tenant)
    return {
        "record_only": True,
        "label": "Records only",
        "notice": (
            "These sent items and distribution lists are records only. "
            "They do not send email, create portal subscribers, or publish portal reports."
        ),
        "updated_at": records.get("updated_at") or "",
        "sent_items": records.get("sent_items") or [],
        "distribution_lists": records.get("distribution_lists") or [],
        "summary": summary(records, tenant),
    }


def match_sent_item(desk_name: object, records: dict[str, Any] | None = None) -> dict[str, Any] | None:
    needle = _text(desk_name, MAX_LABEL).lower()
    if not needle:
        return None
    payload = records if records is not None else {}
    best = None
    best_score = 0
    for item in payload.get("sent_items") or []:
        labels = [
            _text(item.get("item"), MAX_LABEL).lower(),
            _text(item.get("document"), MAX_LABEL).lower(),
            _text(item.get("region"), MAX_LABEL).lower(),
            _text(item.get("tier"), MAX_LABEL).lower(),
        ]
        score = 0
        for label in labels:
            if not label:
                continue
            if label == needle:
                score = max(score, 3)
            elif label in needle or needle in label:
                score = max(score, 2)
        if score > best_score:
            best = item
            best_score = score
    return best if best_score else None
