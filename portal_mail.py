"""Resend delivery for published client-portal reports.

If RESEND_API_KEY is unset, messages are logged and treated as a dry run so
local development and preview deployments keep working.
"""

from __future__ import annotations

import base64
import html
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import requests

import portal_config

RESEND_URL = "https://api.resend.com/emails"
HttpPost = Callable[..., Any]
ROOT = Path(__file__).resolve().parent
EMAIL_ASSET_DIR = ROOT / "static" / "portal"
RISK_COLORS = {
    "SEVERE": "#111827",
    "HIGH": "#DC2626",
    "MODERATE": "#D97706",
    "LOW": "#16A34A",
}
HEADLINE_BADGES = (("A", "#DC2626"), ("B", "#D97706"), ("C", "#0E5A36"))
DISCLAIMER = (
    "Disclaimer: This message contains information that may be privileged or confidential "
    "and is the property of Emerald Solutions. It is intended only for the person to whom it "
    "is addressed. If you are not the intended recipient, you are not authorized to read, print, "
    "retain, copy, disseminate, distribute, or use this message or any part thereof. If you "
    "receive this message in error, please notify the sender immediately and delete all copies "
    "of this message."
)
UNMONITORED_FOOTER = (
    "Please note: riskdesk@emerald-georisk.com is not monitored. Please send any replies "
    "directly to dmillyard@emerald-solutions.com."
)
RECIPIENT_TOKEN = "__PORTAL_RECIPIENT__"


def resend_configured() -> bool:
    return bool((os.environ.get("RESEND_API_KEY") or "").strip())


def attach_pdf_enabled() -> bool:
    raw = (os.environ.get("PORTAL_EMAIL_ATTACH_PDF") or "true").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _escape(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _brief_date(value: str) -> str:
    text = (value or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            moment = datetime.strptime(text, fmt)
            return f"{moment.strftime('%a')} {moment.day} {moment.strftime('%b %Y')}"
        except ValueError:
            continue
    return text


def _risk_level(report: dict[str, Any]) -> str:
    raw = str(report.get("risk") or report.get("risk_level") or report.get("overall_risk") or "").strip().upper()
    aliases = {"MED": "MODERATE", "MEDIUM": "MODERATE", "EXTREME": "SEVERE"}
    level = aliases.get(raw, raw)
    return level if level in RISK_COLORS else ""


def _governorate_pills(report: dict[str, Any]) -> list[tuple[str, int]]:
    counts = report.get("governorate_ratings") or report.get("rating_counts") or {}
    if not isinstance(counts, dict):
        return []
    pills = []
    for label in ("SEVERE", "HIGH", "MODERATE"):
        value = counts.get(label) or counts.get(label.lower()) or counts.get(label.title())
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        pills.append((label, number))
    return pills


def _kpis(report: dict[str, Any]) -> list[dict[str, str]]:
    raw = report.get("kpis") or []
    items = []
    if isinstance(raw, dict):
        raw = [{"label": key, "value": value} for key, value in raw.items()]
    if not isinstance(raw, list):
        return []
    for item in raw[:4]:
        if isinstance(item, dict):
            label = str(item.get("label") or item.get("name") or "").strip()
            value = str(item.get("value") or item.get("count") or "").strip()
        else:
            label, value = "", str(item).strip()
        if label or value:
            items.append({"label": label, "value": value})
    return items


def _ops_strip(report: dict[str, Any]) -> list[tuple[str, str]]:
    mapping = (
        ("MOVEMENT", report.get("movement")),
        ("72H WATCH", report.get("watch_72h") or report.get("watch")),
        ("ACCESS", report.get("access")),
    )
    items = [(label, str(value).strip()) for label, value in mapping if str(value or "").strip()]
    return items


def _inline_asset(filename: str, cid: str) -> dict[str, str] | None:
    path = EMAIL_ASSET_DIR / filename
    if not path.is_file():
        path = EMAIL_ASSET_DIR / "email" / filename
    if not path.is_file():
        return None
    return {
        "filename": path.name,
        "content": base64.b64encode(path.read_bytes()).decode("ascii"),
        "content_id": cid,
    }


def inline_email_assets() -> list[dict[str, str]]:
    assets = [
        _inline_asset("emerald-solutions-group-logo-dark-horizontal.png", "emerald-logo"),
        _inline_asset("icon-mail.png", "icon-mail"),
        _inline_asset("icon-globe.png", "icon-globe"),
        _inline_asset("icon-facebook.png", "icon-facebook"),
        _inline_asset("icon-instagram.png", "icon-instagram"),
        _inline_asset("icon-linkedin.png", "icon-linkedin"),
        _inline_asset("icon-x.png", "icon-x"),
    ]
    return [item for item in assets if item]


def _recipient_label(recipient: str) -> str:
    text = (recipient or "").strip()
    if not text or text == RECIPIENT_TOKEN:
        return "Colleague"
    local = text.split("@", 1)[0].replace(".", " ").replace("_", " ").strip()
    return local.title() if local else text


def render_html(payload_html: str, recipient: str) -> str:
    return payload_html.replace(RECIPIENT_TOKEN, _escape(_recipient_label(recipient)))


def render_text(payload_text: str, recipient: str) -> str:
    return payload_text.replace(RECIPIENT_TOKEN, _recipient_label(recipient))


def build_alert_email(
    *,
    tenant: dict[str, Any],
    report: dict[str, Any],
    portal_url: str,
    pdf_bytes: bytes | None = None,
    attach_pdf: bool | None = None,
    recipient: str = RECIPIENT_TOKEN,
) -> dict[str, Any]:
    """Return a Resend payload with the Emerald single-screen briefing layout."""
    headlines = [str(item).strip() for item in (report.get("headlines") or []) if str(item).strip()][:3]
    title = str(report.get("title") or "Intelligence report")
    region = str(report.get("region") or "")
    tier = str(report.get("tier") or "")
    report_date = str(report.get("report_date") or "")
    brief_date = _brief_date(report_date)
    tenant_name = str(tenant.get("name") or "Emerald Solutions")
    from_email = portal_config.from_email_for(tenant)
    bcc_email = portal_config.bcc_email_for(tenant)
    reply_to = portal_config.reply_to_email_for(tenant)
    risk = _risk_level(report)
    pills = _governorate_pills(report)
    kpis = _kpis(report)
    ops = _ops_strip(report)
    summary = str(report.get("summary") or report.get("executive_summary") or "").strip()
    coverage = str(report.get("coverage_window") or report.get("coverage") or "").strip()
    subject = f"{region} {tier} Brief · {brief_date}".strip()
    greeting_name = RECIPIENT_TOKEN if recipient == RECIPIENT_TOKEN else _recipient_label(recipient)

    pill_html = "".join(
        f'<span style="display:inline-block;margin:0 6px 0 0;padding:2px 8px;border-radius:999px;'
        f'background:{RISK_COLORS[label]};color:#FFFFFF;font:700 10px/16px Arial,sans-serif;">'
        f"{count} {label}</span>"
        for label, count in pills
    )
    risk_html = ""
    if risk:
        risk_html = (
            f'<span style="display:inline-block;padding:4px 10px;border-radius:4px;background:{RISK_COLORS[risk]};'
            f'color:#FFFFFF;font:800 11px/14px Arial,sans-serif;letter-spacing:0.08em;">{_escape(risk)}</span>'
        )
    kpi_html = ""
    if kpis:
        cells = []
        width = f"{100 // max(len(kpis), 1)}%"
        for item in kpis:
            cells.append(
                f'<td width="{width}" align="center" style="padding:8px 6px;border-right:1px solid #E5E7EB;">'
                f'<div style="font:700 16px/18px Arial,sans-serif;color:#071A14;">{_escape(item["value"])}</div>'
                f'<div style="font:600 10px/14px Arial,sans-serif;color:#4B5563;letter-spacing:0.06em;">'
                f'{_escape(item["label"]).upper()}</div></td>'
            )
        kpi_html = (
            '<tr><td style="padding:0;">'
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
            'style="background:#F8FAF9;border-bottom:1px solid #E5E7EB;"><tr>'
            + "".join(cells)
            + "</tr></table></td></tr>"
        )
    headline_html = ""
    if headlines:
        rows = []
        for index, line in enumerate(headlines):
            letter, color = HEADLINE_BADGES[index]
            rows.append(
                "<tr>"
                f'<td width="22" valign="top" style="padding:0 8px 6px 0;">'
                f'<span style="display:inline-block;width:18px;height:18px;border-radius:4px;background:{color};'
                f'color:#FFFFFF;font:800 11px/18px Arial,sans-serif;text-align:center;">{letter}</span></td>'
                f'<td valign="top" style="padding:0 0 6px;font:600 13px/18px Arial,sans-serif;color:#071A14;">{_escape(line)}</td>'
                "</tr>"
            )
        headline_html = (
            '<tr><td style="padding:10px 16px 4px;">'
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0">'
            + "".join(rows)
            + "</table></td></tr>"
        )
    ops_html = ""
    if ops:
        badges = "".join(
            f'<div style="margin:0 0 6px;"><span style="display:inline-block;padding:2px 7px;border-radius:4px;'
            f'background:#0E5A36;color:#FFFFFF;font:800 10px/14px Arial,sans-serif;letter-spacing:0.06em;">{_escape(label)}</span> '
            f'<span style="font:600 12px/16px Arial,sans-serif;color:#071A14;">{_escape(text)}</span></div>'
            for label, text in ops
        )
        ops_html = f'<tr><td style="padding:4px 16px 10px;">{badges}</td></tr>'
    elif summary:
        ops_html = (
            f'<tr><td style="padding:4px 16px 10px;font:400 13px/18px Arial,sans-serif;color:#1F2937;">'
            f"{_escape(summary)}</td></tr>"
        )

    html_body = f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:#071A14;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#071A14;padding:12px 8px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;background:#FFFFFF;border-collapse:collapse;">
          <tr><td style="height:3px;background:#10B981;font-size:0;line-height:0;">&nbsp;</td></tr>
          <tr>
            <td style="background:#071A14;padding:10px 16px 8px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td valign="middle">
                    <img src="cid:emerald-logo" alt="Emerald Solutions Group" width="168" style="display:block;border:0;height:auto;">
                  </td>
                  <td valign="middle" align="right">{risk_html}</td>
                </tr>
              </table>
              <div style="padding-top:8px;font:700 14px/18px Arial,sans-serif;color:#F4FFF9;">{_escape(region)} {_escape(tier)} Brief · {_escape(brief_date)}</div>
              <div style="padding-top:6px;">{pill_html}</div>
              <div style="padding-top:4px;font:400 11px/14px Arial,sans-serif;color:#A7C4B8;">{_escape(coverage)}</div>
            </td>
          </tr>
          {kpi_html}
          <tr>
            <td style="padding:12px 16px 4px;font:400 13px/18px Arial,sans-serif;color:#071A14;">
              Dear {_escape(greeting_name)}, please kindly find attached {_escape(title)}.
            </td>
          </tr>
          {headline_html}
          {ops_html}
          <tr>
            <td style="padding:8px 16px 4px;font:400 13px/18px Arial,sans-serif;color:#071A14;">Kind regards,</td>
          </tr>
          <tr>
            <td style="padding:0 16px 8px;font:400 13px/18px Arial,sans-serif;color:#0E5A36;">
              <strong style="color:#0E5A36;">Dawn</strong> Millyard<br>
              Emerald Solutions Group
            </td>
          </tr>
          <tr>
            <td style="padding:0 16px 10px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td valign="middle" width="220">
                    <img src="cid:emerald-logo" alt="Emerald Solutions Group" width="180" style="display:block;border:0;height:auto;">
                  </td>
                  <td valign="middle" style="font:400 12px/18px Arial,sans-serif;color:#0E5A36;">
                    <img src="cid:icon-mail" alt="" width="14" height="14" style="vertical-align:middle;border:0;">
                    <a href="mailto:dmillyard@emerald-solutions.com" style="color:#0E5A36;text-decoration:none;">dmillyard@emerald-solutions.com</a><br>
                    <img src="cid:icon-globe" alt="" width="14" height="14" style="vertical-align:middle;border:0;">
                    <a href="https://www.emerald-solutions.com" style="color:#0E5A36;text-decoration:none;">www.emerald-solutions.com</a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:0 16px 10px;">
              <a href="https://www.facebook.com/" style="text-decoration:none;"><img src="cid:icon-facebook" alt="Facebook" width="28" height="28" style="border:0;margin-right:6px;"></a>
              <a href="https://www.instagram.com/" style="text-decoration:none;"><img src="cid:icon-instagram" alt="Instagram" width="28" height="28" style="border:0;margin-right:6px;"></a>
              <a href="https://www.linkedin.com/" style="text-decoration:none;"><img src="cid:icon-linkedin" alt="LinkedIn" width="28" height="28" style="border:0;margin-right:6px;"></a>
              <a href="https://x.com/" style="text-decoration:none;"><img src="cid:icon-x" alt="X" width="28" height="28" style="border:0;"></a>
            </td>
          </tr>
          <tr>
            <td style="padding:0 16px 10px;font:italic 11px/15px Arial,sans-serif;color:#0E5A36;">{_escape(DISCLAIMER)}</td>
          </tr>
          <tr><td style="padding:0 16px;"><hr style="border:0;border-top:1px solid #D1D5DB;margin:0;"></td></tr>
          <tr>
            <td style="padding:8px 16px 14px;font:400 11px/15px Arial,sans-serif;color:#4B5563;">{_escape(UNMONITORED_FOOTER)}</td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
    text_lines = [
        f"{region} {tier} Brief · {brief_date}",
        f"Dear {greeting_name}, please kindly find attached {title}.",
        "",
    ]
    for index, line in enumerate(headlines):
        text_lines.append(f"{HEADLINE_BADGES[index][0]}. {line}")
    if ops:
        text_lines.append("")
        for label, text in ops:
            text_lines.append(f"{label}: {text}")
    elif summary:
        text_lines.extend(["", summary])
    text_lines.extend(
        [
            "",
            "Kind regards,",
            "Dawn Millyard",
            "Emerald Solutions Group",
            "dmillyard@emerald-solutions.com",
            "www.emerald-solutions.com",
            "",
            DISCLAIMER,
            "",
            UNMONITORED_FOOTER,
            "",
            f"Portal: {portal_url}",
        ]
    )
    payload: dict[str, Any] = {
        "from": from_email,
        "to": [],
        "subject": subject,
        "html": html_body,
        "text": "\n".join(text_lines),
        "inline_assets": inline_email_assets(),
    }
    if bcc_email:
        payload["bcc"] = [bcc_email]
    if reply_to:
        payload["reply_to"] = reply_to
    should_attach = attach_pdf_enabled() if attach_pdf is None else bool(attach_pdf)
    if should_attach and pdf_bytes:
        filename = str(report.get("filename") or "report.pdf")
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
        payload["attachments"] = [
            {
                "filename": filename,
                "content": base64.b64encode(pdf_bytes).decode("ascii"),
            }
        ]
    payload["_dry_run"] = not resend_configured()
    payload["_portal_url"] = portal_url
    payload["_tenant_name"] = tenant_name
    return payload


def send_alert(
    *,
    recipients: list[str],
    payload: dict[str, Any],
    http_post: HttpPost | None = None,
) -> dict[str, Any]:
    """Send one message per recipient. Dry-run when the API key is missing."""
    cleaned = []
    seen = set()
    for item in recipients:
        email = str(item or "").strip().lower()
        if email and email not in seen and "@" in email:
            seen.add(email)
            cleaned.append(email)
    result = {
        "ok": True,
        "dry_run": not resend_configured(),
        "attempted": len(cleaned),
        "delivered": 0,
        "failed": 0,
        "recipients": cleaned,
        "errors": [],
        "payload_preview": {
            "from": payload.get("from"),
            "bcc": payload.get("bcc") or [],
            "reply_to": payload.get("reply_to") or "",
            "subject": payload.get("subject"),
            "html": payload.get("html"),
            "text": payload.get("text"),
            "attachments": bool(payload.get("attachments")),
        },
    }
    if not cleaned:
        result["ok"] = True
        return result
    if not resend_configured():
        print(
            "Portal email dry-run: RESEND_API_KEY is unset. "
            f"{len(cleaned)} subscriber alert(s) were not sent."
        )
        result["delivered"] = 0
        return result
    poster = http_post or requests.post
    api_key = (os.environ.get("RESEND_API_KEY") or "").strip()
    for email in cleaned:
        attachments = list(payload.get("inline_assets") or [])
        attachments.extend(payload.get("attachments") or [])
        body = {
            "from": payload["from"],
            "to": [email],
            "subject": payload["subject"],
            "html": render_html(str(payload["html"]), email),
            "text": render_text(str(payload["text"]), email),
        }
        if payload.get("bcc"):
            body["bcc"] = payload["bcc"]
        if payload.get("reply_to"):
            body["reply_to"] = payload["reply_to"]
        if attachments:
            body["attachments"] = attachments
        try:
            response = poster(
                RESEND_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                data=json.dumps(body),
                timeout=20,
            )
            status = int(getattr(response, "status_code", 0) or 0)
            if 200 <= status < 300:
                result["delivered"] += 1
            else:
                result["failed"] += 1
                snippet = ""
                try:
                    snippet = str(getattr(response, "text", "") or "")[:180]
                except Exception:
                    snippet = ""
                result["errors"].append(f"{email}: HTTP {status} {snippet}".strip())
        except Exception as exc:
            result["failed"] += 1
            result["errors"].append(f"{email}: {exc.__class__.__name__}")
    result["ok"] = result["failed"] == 0
    return result
