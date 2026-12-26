"""Resend delivery for published client-portal reports.

If RESEND_API_KEY is unset, messages are logged and treated as a dry run so
local development and preview deployments keep working.
"""

from __future__ import annotations

import html
import json
import os
from typing import Any, Callable

import requests

import portal_config

RESEND_URL = "https://api.resend.com/emails"
HttpPost = Callable[..., Any]


def resend_configured() -> bool:
    return bool((os.environ.get("RESEND_API_KEY") or "").strip())


def attach_pdf_enabled() -> bool:
    raw = (os.environ.get("PORTAL_EMAIL_ATTACH_PDF") or "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _escape(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def build_alert_email(
    *,
    tenant: dict[str, Any],
    report: dict[str, Any],
    portal_url: str,
    pdf_bytes: bytes | None = None,
    attach_pdf: bool | None = None,
) -> dict[str, Any]:
    """Return a Resend payload with HTML, plain text, and optional PDF."""
    headlines = [str(item).strip() for item in (report.get("headlines") or []) if str(item).strip()]
    while len(headlines) < 3:
        headlines.append("")
    headlines = headlines[:3]
    title = str(report.get("title") or "Intelligence report")
    region = str(report.get("region") or "")
    tier = str(report.get("tier") or "")
    report_date = str(report.get("report_date") or "")
    tenant_name = str(tenant.get("name") or "Emerald Solutions")
    theme = str(tenant.get("theme") or "#071A14")
    accent = str(tenant.get("accent") or "#3DDC97")
    from_email = portal_config.from_email_for(tenant)
    bcc_email = portal_config.bcc_email_for(tenant, tenant.get("bcc_override"))
    reply_to = portal_config.reply_to_email_for(tenant, tenant.get("reply_to_override"))
    subject = f"{tenant_name}: {tier} — {region} ({report_date})"
    text_lines = [
        f"{tenant_name} intelligence alert",
        "",
        title,
        f"{tier} · {region} · {report_date}",
        "",
        "Headlines:",
    ]
    for index, line in enumerate(headlines, start=1):
        if line:
            text_lines.append(f"{index}. {line}")
    text_lines.extend(["", f"Open the portal: {portal_url}", ""])
    text_body = "\n".join(text_lines)
    headline_html = "".join(
        f'<li style="margin:0 0 10px;color:#F4FFF9;">{_escape(line)}</li>'
        for line in headlines
        if line
    )
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:{theme};color:#F4FFF9;font-family:Georgia,'Times New Roman',serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{theme};padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="560" cellspacing="0" cellpadding="0" style="max-width:560px;background:#0C2A20;border:1px solid #1F4A3A;border-radius:16px;padding:28px;">
          <tr><td style="font-family:Arial,sans-serif;letter-spacing:0.16em;font-size:11px;color:{accent};font-weight:700;">{_escape(tenant_name).upper()}</td></tr>
          <tr><td style="padding-top:10px;font-size:26px;line-height:1.25;color:#F4FFF9;">{_escape(title)}</td></tr>
          <tr><td style="padding-top:8px;font-family:Arial,sans-serif;font-size:13px;color:#A7C4B8;">{_escape(tier)} · {_escape(region)} · {_escape(report_date)}</td></tr>
          <tr><td style="padding-top:18px;"><ol style="padding-left:18px;margin:0;">{headline_html}</ol></td></tr>
          <tr><td style="padding-top:22px;">
            <a href="{_escape(portal_url)}" style="display:inline-block;background:{accent};color:{theme};text-decoration:none;font-family:Arial,sans-serif;font-weight:700;padding:12px 18px;border-radius:999px;">Open client portal</a>
          </td></tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
    payload: dict[str, Any] = {
        "from": from_email,
        "to": [],
        "subject": subject,
        "html": html_body,
        "text": text_body,
    }
    if bcc_email:
        payload["bcc"] = [bcc_email]
    if reply_to:
        payload["reply_to"] = reply_to
    should_attach = attach_pdf_enabled() if attach_pdf is None else bool(attach_pdf)
    if should_attach and pdf_bytes:
        import base64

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
        body = {
            "from": payload["from"],
            "to": [email],
            "subject": payload["subject"],
            "html": payload["html"],
            "text": payload["text"],
        }
        if payload.get("bcc"):
            body["bcc"] = payload["bcc"]
        if payload.get("reply_to"):
            body["reply_to"] = payload["reply_to"]
        if payload.get("attachments"):
            body["attachments"] = payload["attachments"]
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
