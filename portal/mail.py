"""Resend delivery for published portal reports.

When RESEND_API_KEY is unset the sender logs a dry-run and returns without
raising, so local development and preview deployments keep working.
"""

from __future__ import annotations

import html
import os
from typing import Any

import requests

from portal.tenants import Tenant, get_tenant

RESEND_URL = "https://api.resend.com/emails"
DEFAULT_FROM = "riskdesk@emerald-georisk.com"


def from_email(tenant: Tenant | None = None) -> str:
    configured = (os.environ.get("FROM_EMAIL") or "").strip()
    if configured:
        return configured
    if tenant and tenant.from_email_default:
        return tenant.from_email_default
    return DEFAULT_FROM


def resend_configured() -> bool:
    return bool((os.environ.get("RESEND_API_KEY") or "").strip())


def attach_pdf_enabled(override: bool | None = None) -> bool:
    if override is not None:
        return bool(override)
    flag = (os.environ.get("PORTAL_EMAIL_ATTACH_PDF") or "").strip().lower()
    return flag in {"1", "true", "yes", "on"}


def portal_link(tenant: Tenant, report_id: str, base_url: str | None = None) -> str:
    origin = (base_url or os.environ.get("PUBLIC_BASE_URL") or tenant.portal_origin_default).rstrip("/")
    if tenant.slug == "emerald" and "emerald-georisk.com" in origin:
        return f"{origin}/portal/reports/{report_id}"
    return f"{origin}/portal/{tenant.slug}/reports/{report_id}"


def build_email(
    *,
    tenant_slug: str,
    report: dict[str, Any],
    recipient: str,
    portal_url: str,
    pdf_bytes: bytes | None = None,
    attach_pdf: bool | None = None,
) -> dict[str, Any]:
    tenant = get_tenant(tenant_slug) or get_tenant("emerald")
    assert tenant is not None
    headlines = list(report.get("headlines") or [])[:3]
    while len(headlines) < 3:
        headlines.append("")
    title = str(report.get("title") or "Intelligence report")
    region = str(report.get("region") or "")
    tier = str(report.get("tier") or "")
    report_date = str(report.get("report_date") or "")
    subject = f"{tenant.short_name}: {tier} — {title}"
    text_lines = [
        f"{tenant.name}",
        f"{tier} | {region} | {report_date}",
        title,
        "",
        "Headlines",
        f"1. {headlines[0]}",
        f"2. {headlines[1]}",
        f"3. {headlines[2]}",
        "",
        f"Open the report: {portal_url}",
    ]
    headline_html = "".join(
        f"<li style=\"margin:0 0 8px;\">{html.escape(line)}</li>" for line in headlines if line
    )
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:{tenant.theme_bg};color:#E8F5EF;font-family:Segoe UI,system-ui,sans-serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{tenant.theme_bg};padding:24px 12px;">
    <tr><td align="center">
      <table role="presentation" width="560" cellspacing="0" cellpadding="0" style="max-width:560px;background:{tenant.theme_panel};border:1px solid {tenant.theme_line};border-radius:16px;padding:28px;">
        <tr><td>
          <p style="margin:0 0 8px;letter-spacing:0.14em;font-size:11px;font-weight:800;color:{tenant.theme_accent};">{html.escape(tenant.short_name.upper())}</p>
          <h1 style="margin:0 0 8px;font-size:22px;line-height:1.3;color:#F4FFF9;">{html.escape(title)}</h1>
          <p style="margin:0 0 18px;color:#9BB8AC;">{html.escape(tier)} · {html.escape(region)} · {html.escape(report_date)}</p>
          <ol style="margin:0 0 22px;padding-left:18px;color:#E8F5EF;">{headline_html}</ol>
          <p style="margin:0;"><a href="{html.escape(portal_url)}" style="display:inline-block;background:{tenant.theme_accent};color:{tenant.theme_bg};text-decoration:none;font-weight:800;padding:12px 16px;border-radius:10px;">Open in the client portal</a></p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>
"""
    payload: dict[str, Any] = {
        "from": from_email(tenant),
        "to": [recipient],
        "subject": subject,
        "html": html_body,
        "text": "\n".join(text_lines),
    }
    if pdf_bytes and attach_pdf_enabled(attach_pdf):
        import base64

        filename = str(report.get("pdf_name") or f"{report.get('id') or 'report'}.pdf")
        payload["attachments"] = [
            {
                "filename": filename,
                "content": base64.b64encode(pdf_bytes).decode("ascii"),
            }
        ]
    return payload


def send_email(payload: dict[str, Any]) -> dict[str, Any]:
    """Send one Resend message, or dry-run when the API key is missing."""
    if not resend_configured():
        print(
            "Portal email dry-run: RESEND_API_KEY is unset. "
            f"Would send '{payload.get('subject')}' to {payload.get('to')}."
        )
        return {"ok": True, "dry_run": True, "id": None, "status": "dry_run"}
    try:
        response = requests.post(
            RESEND_URL,
            headers={
                "Authorization": f"Bearer {os.environ.get('RESEND_API_KEY', '').strip()}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=20,
        )
    except requests.RequestException as exc:
        return {"ok": False, "dry_run": False, "id": None, "status": "error", "detail": exc.__class__.__name__}
    if response.status_code >= 400:
        detail = (response.text or "")[:240]
        return {"ok": False, "dry_run": False, "id": None, "status": "error", "detail": detail}
    body = {}
    try:
        body = response.json()
    except ValueError:
        body = {}
    return {"ok": True, "dry_run": False, "id": body.get("id"), "status": "sent"}
