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
PORTAL_ASSET_DIR = ROOT / "static" / "portal"
EMAIL_ASSET_DIR = PORTAL_ASSET_DIR / "email"
HEADLINE_BADGES = (("A", "#DC2626"), ("B", "#0E5A36"), ("C", "#D97706"))
OPS_BADGES = {
    "MOVEMENT": ("#071A14", "#6EE7B7"),
    "72H WATCH": ("#D97706", "#FFFFFF"),
    "ACCESS": ("#0E5A36", "#FFFFFF"),
}
DEFAULT_KPI_VALUE_COLORS = ("#071A14", "#15803D", "#B45309", "#B91C1C")
DEFAULT_KPI_LABEL_COLORS = ("#0E5A36", "#4B5563", "#4B5563", "#4B5563")
DISCLAIMER = (
    "Disclaimer:  This message contains information that may be privileged or confidential "
    "and is the property of Emerald Solutions. It is intended only for the person to whom it "
    "is addressed.  If you are not the intended recipient, you are not authorized to read, print, "
    "retain, copy, disseminate, distribute, or use this message or any part thereof.  If you "
    "receive this message in error, please notify the sender immediately and delete all copies "
    "of this message."
)
UNMONITORED_FOOTER = (
    "Please note: riskdesk@emerald-georisk.com is not monitored. Please send any replies "
    "directly to dmillyard@emerald-solutions.com."
)
RECIPIENT_TOKEN = "__PORTAL_RECIPIENT__"
OPENER_HTML_TOKEN = "__PORTAL_OPENER_HTML__"
OPENER_TEXT_TOKEN = "__PORTAL_OPENER_TEXT__"
SIGNATURE_HTML = """<div style="margin-top: 22px; font-family: Arial, Helvetica, sans-serif; color: #0E5A36;">
  <div style="font-size: 17px; line-height: 1.3; color: #0E5A36;">
    <strong style="font-weight: 700;">Dawn</strong> Millyard
  </div>
  <div style="font-size: 14px; line-height: 1.35; color: #0E5A36; margin-bottom: 12px;">
    Emerald Solutions Group
  </div>

  <table cellpadding="0" cellspacing="0" border="0" style="border-collapse: collapse; margin-bottom: 12px;">
    <tr>
      <td style="vertical-align: middle; padding-right: 26px;">
        <img src="cid:emerald-sig-logo" alt="Emerald Solutions Group" width="165" style="display: block; height: auto; border: 0;" />
      </td>
      <td style="vertical-align: middle;">
        <table cellpadding="0" cellspacing="0" border="0" style="border-collapse: collapse;">
          <tr>
            <td style="vertical-align: middle; padding: 0 8px 8px 0;">
              <img src="cid:emerald-sig-mail" alt="" width="16" style="display: block; height: auto; border: 0;" />
            </td>
            <td style="vertical-align: middle; padding: 0 0 8px 0; font-size: 14px; font-weight: 600; color: #111111;">
              <a href="mailto:dmillyard@emerald-solutions.com" style="color: #111111; text-decoration: none;">dmillyard@emerald-solutions.com</a>
            </td>
          </tr>
          <tr>
            <td style="vertical-align: middle; padding: 0 8px 0 0;">
              <img src="cid:emerald-sig-globe" alt="" width="16" style="display: block; height: auto; border: 0;" />
            </td>
            <td style="vertical-align: middle; padding: 0; font-size: 14px; font-weight: 600; color: #111111;">
              <a href="https://www.emerald-solutions.com" style="color: #111111; text-decoration: none;">www.emerald-solutions.com</a>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>

  <div style="margin: 10px 0 14px 0;">
    <img src="cid:emerald-sig-social" alt="Facebook, Instagram, LinkedIn, X" width="132" style="display: block; height: auto; border: 0;" />
  </div>

  <p style="font-size: 12px; line-height: 1.45; font-style: italic; color: #0E5A36; margin: 0 0 14px 0; max-width: 600px;">
    Disclaimer:&nbsp; This message contains information that may be privileged or confidential and is the property of Emerald Solutions. It is intended only for the person to whom it is addressed.&nbsp; If you are not the intended recipient, you are not authorized to read, print, retain, copy, disseminate, distribute, or use this message or any part thereof.&nbsp; If you receive this message in error, please notify the sender immediately and delete all copies of this message.
  </p>
</div>"""


def resend_configured() -> bool:
    return bool((os.environ.get("RESEND_API_KEY") or "").strip())


def attach_pdf_enabled() -> bool:
    raw = (os.environ.get("PORTAL_EMAIL_ATTACH_PDF") or "true").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _escape(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _parse_report_date(value: str) -> datetime | None:
    text = (value or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _long_date(value: str) -> str:
    moment = _parse_report_date(value)
    if moment is None:
        return (value or "").strip()
    return f"{moment.day} {moment.strftime('%B %Y')}"


def _masthead_date(value: str) -> str:
    moment = _parse_report_date(value)
    if moment is None:
        return (value or "").strip()
    return f"{moment.strftime('%A')} {moment.day} {moment.strftime('%B %Y')}"


def briefing_heading(region: str, tier: str) -> str:
    heading = " ".join(part for part in (str(region or "").strip(), str(tier or "").strip()) if part)
    while " Brief Brief" in heading:
        heading = heading.replace(" Brief Brief", " Brief")
    return heading.strip()


def briefing_product_name(region: str, tier: str) -> str:
    heading = briefing_heading(region, tier)
    if heading:
        return f"Emerald Solutions {heading}"
    return "Emerald Solutions"


def email_subject(region: str, tier: str, report_date: str) -> str:
    product = briefing_product_name(region, tier)
    long_date = _long_date(report_date)
    if long_date:
        return f"{product} – {long_date}"
    return product


def hero_logo_for(region: str) -> dict[str, Any]:
    if str(region or "").strip().lower() == "syria":
        return {
            "path": EMAIL_ASSET_DIR / "emerald-solutions-syria-logo-dark.png",
            "filename": "emerald-solutions-syria-logo-dark.png",
            "alt": "Emerald Solutions Syria",
            "width": 136,
        }
    return {
        "path": PORTAL_ASSET_DIR / "emerald-solutions-group-logo-dark-horizontal.png",
        "filename": "emerald-solutions-group-logo-dark-horizontal.png",
        "alt": "Emerald Solutions Group",
        "width": 168,
    }


def _risk_rating(report: dict[str, Any]) -> str:
    return str(report.get("risk_rating") or "").strip()


def _risk_badge_color(label: str) -> str:
    text = label.upper()
    if "SEVERE" in text:
        return "#111827"
    if "HIGH" in text:
        return "#DC2626"
    if "MODERATE" in text or "MEDIUM" in text:
        return "#D97706"
    if "LOW" in text:
        return "#16A34A"
    return "#DC2626"


def _rating_badges(report: dict[str, Any]) -> list[dict[str, str]]:
    raw = report.get("rating_badges") or []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = [part.strip() for part in raw.split(",") if part.strip()]
    if not isinstance(raw, list):
        return []
    badges = []
    for item in raw:
        if isinstance(item, dict):
            label = str(item.get("label") or item.get("name") or "").strip()
            if not label:
                continue
            badges.append(
                {
                    "label": label,
                    "bg": str(item.get("bg") or item.get("background") or "#111827").strip() or "#111827",
                    "border": str(item.get("border") or "").strip(),
                    "color": str(item.get("color") or "#FFFFFF").strip() or "#FFFFFF",
                }
            )
        else:
            label = str(item or "").strip()
            if label:
                badges.append({"label": label, "bg": "#111827", "border": "", "color": "#FFFFFF"})
    return badges


def _kpis(report: dict[str, Any]) -> list[dict[str, str]]:
    raw = report.get("kpis") or []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    items = []
    if isinstance(raw, dict):
        raw = [{"label": key, "value": value} for key, value in raw.items()]
    if not isinstance(raw, list):
        return []
    for index, item in enumerate(raw[:4]):
        if isinstance(item, dict):
            label = str(item.get("label") or item.get("name") or "").strip()
            value = str(item.get("value") or item.get("count") or "").strip()
            color = str(item.get("color") or DEFAULT_KPI_VALUE_COLORS[index % 4]).strip()
            label_color = str(item.get("label_color") or DEFAULT_KPI_LABEL_COLORS[index % 4]).strip()
        else:
            label, value = "", str(item).strip()
            color = DEFAULT_KPI_VALUE_COLORS[index % 4]
            label_color = DEFAULT_KPI_LABEL_COLORS[index % 4]
        if label or value:
            items.append(
                {
                    "label": label,
                    "value": value,
                    "color": color or DEFAULT_KPI_VALUE_COLORS[index % 4],
                    "label_color": label_color or DEFAULT_KPI_LABEL_COLORS[index % 4],
                }
            )
    return items


def _ops_strip(report: dict[str, Any]) -> list[tuple[str, str]]:
    mapping = (
        ("MOVEMENT", report.get("movement")),
        ("72H WATCH", report.get("watch_72h") or report.get("watch")),
        ("ACCESS", report.get("access")),
    )
    return [(label, str(value).strip()) for label, value in mapping if str(value or "").strip()]


def _format_headline(line: str) -> str:
    text = str(line or "").strip()
    for separator in (" — ", ": "):
        if separator in text:
            lead, rest = text.split(separator, 1)
            if lead.strip() and rest.strip():
                marker = separator.strip()
                return f"<strong>{_escape(lead.strip())}{_escape(marker)}</strong> {_escape(rest.strip())}"
    return _escape(text)


def _inline_file(path: Path, cid: str) -> dict[str, str] | None:
    if not path.is_file():
        return None
    return {
        "filename": path.name,
        "content": base64.b64encode(path.read_bytes()).decode("ascii"),
        "content_id": cid,
    }


def inline_email_assets(report: dict[str, Any] | None = None) -> list[dict[str, str]]:
    region = str((report or {}).get("region") or "")
    logo = hero_logo_for(region)
    assets = [
        _inline_file(logo["path"], "emerald-hero-logo"),
        _inline_file(EMAIL_ASSET_DIR / "emerald-logo-sig.png", "emerald-sig-logo"),
        _inline_file(EMAIL_ASSET_DIR / "icon-mail.png", "emerald-sig-mail"),
        _inline_file(EMAIL_ASSET_DIR / "icon-globe.png", "emerald-sig-globe"),
        _inline_file(EMAIL_ASSET_DIR / "social-icons.png", "emerald-sig-social"),
    ]
    return [item for item in assets if item]


def _recipient_label(recipient: str) -> str:
    text = (recipient or "").strip()
    if not text or text == RECIPIENT_TOKEN:
        return "Colleague"
    local = text.split("@", 1)[0].replace(".", " ").replace("_", " ").strip()
    return local.title() if local else text


def clean_recipient_name(value: object) -> str:
    return " ".join(str(value or "").split())[:80]


def _collapse_brief(value: str) -> str:
    text = " ".join(str(value or "").split())
    while " Brief Brief" in text:
        text = text.replace(" Brief Brief", " Brief")
    return text


def report_label(report: dict[str, Any]) -> str:
    region = str(report.get("region") or "").strip()
    tier = str(report.get("tier") or "").strip()
    report_date = str(report.get("report_date") or "").strip()
    heading = briefing_heading(region, tier)
    long_date = _long_date(report_date)
    constructed = f"{heading} – {long_date}" if heading and long_date else (heading or long_date)
    title = _collapse_brief(str(report.get("title") or ""))
    if title:
        lowered = title.lower()
        has_region = bool(region) and region.lower() in lowered
        has_tier = bool(tier) and tier.lower() in lowered
        has_date = bool(long_date) and (
            long_date.lower() in lowered
            or report_date in title
            or _masthead_date(report_date).lower() in lowered
        )
        if has_region and has_tier and has_date:
            return title
    return constructed or title or "Intelligence report"


def greeting_html(name: str) -> str:
    cleaned = clean_recipient_name(name)
    if cleaned:
        return f"Dear {_escape(cleaned)}, we hope you and the team are keeping well."
    return "We hope you and the team are keeping well."


def greeting_text(name: str) -> str:
    cleaned = clean_recipient_name(name)
    if cleaned:
        return f"Dear {cleaned}, we hope you and the team are keeping well."
    return "We hope you and the team are keeping well."


def attached_html(label_html: str) -> str:
    return f"Please kindly find attached <strong>{label_html}</strong>."


def attached_text(label: str) -> str:
    return f"Please kindly find attached {label}."


def render_html(payload_html: str, recipient: str, name: str = "") -> str:
    html_body = payload_html.replace(RECIPIENT_TOKEN, _escape(_recipient_label(recipient)))
    return html_body


def render_text(payload_text: str, recipient: str, name: str = "") -> str:
    return payload_text.replace(RECIPIENT_TOKEN, _recipient_label(recipient))


def personalize_html(payload: dict[str, Any], recipient: str, name: str = "") -> str:
    html_body = render_html(str(payload.get("html") or ""), recipient, name)
    return html_body.replace(greeting_html(""), greeting_html(name), 1)


def personalize_text(payload: dict[str, Any], recipient: str, name: str = "") -> str:
    text_body = render_text(str(payload.get("text") or ""), recipient, name)
    return text_body.replace(greeting_text(""), greeting_text(name), 1)


def _badge_html(badges: list[dict[str, str]], window_label: str) -> str:
    if not badges and not window_label:
        return ""
    parts = []
    for index, badge in enumerate(badges):
        border = f"border: 1px solid {badge['border']}; " if badge.get("border") else ""
        margin = "margin-right: 6px;" if index == len(badges) - 1 and window_label else "margin-right: 4px;"
        parts.append(
            f'<span style="display: inline-block; background-color: {_escape(badge["bg"])}; {border}'
            f'color: {_escape(badge["color"])}; font-weight: 700; padding: 2px 7px; border-radius: 3px; {margin}">'
            f'{_escape(badge["label"])}</span>'
        )
    if window_label:
        parts.append(
            f'<span style="color: #9CA3AF; font-size: 10.5px;">{_escape(window_label)}</span>'
        )
    return (
        '<div style="margin-top: 8px; font-size: 10px; line-height: 1.6;">'
        + "".join(parts)
        + "</div>"
    )


def _kpi_html(kpis: list[dict[str, str]]) -> str:
    if not kpis:
        return ""
    cells = []
    width = f"{100 // max(len(kpis), 1)}%"
    for index, item in enumerate(kpis):
        border = "" if index == len(kpis) - 1 else "border-right: 1px solid #E2E8F0; "
        cells.append(
            f'<td width="{width}" align="center" style="{border}padding: 0 4px;">'
            f'<div style="font-size: 18px; font-weight: 800; color: {_escape(item["color"])}; line-height: 1.1;">'
            f'{_escape(item["value"])}</div>'
            f'<div style="font-size: 9.5px; font-weight: 700; color: {_escape(item["label_color"])}; '
            f'text-transform: uppercase;">{_escape(item["label"])}</div></td>'
        )
    return (
        "<tr>"
        '<td style="background-color: #F8FAF9; border-bottom: 1px solid #E2E8F0; padding: 10px 14px;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        + "".join(cells)
        + "</tr></table></td></tr>"
    )


def _headline_html(headlines: list[str]) -> str:
    if not headlines:
        return ""
    rows = []
    last = len(headlines) - 1
    for index, line in enumerate(headlines):
        letter, color = HEADLINE_BADGES[index]
        badge_pad = "padding: 0;" if index == last else "padding: 0 0 7px 0;"
        text_pad = "padding: 0 0 0 6px;" if index == last else "padding: 0 0 7px 6px;"
        rows.append(
            "<tr>"
            f'<td width="24" style="{badge_pad} vertical-align: top;">'
            f'<span style="display: inline-block; width: 18px; height: 18px; line-height: 18px; text-align: center; '
            f'background-color: {color}; color: #FFFFFF; font-size: 10px; font-weight: 800; border-radius: 3px;">'
            f"{letter}</span></td>"
            f'<td style="{text_pad} font-size: 13px; line-height: 1.4; color: #1F2937;">'
            f"{_format_headline(line)}</td></tr>"
        )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom: 14px;">'
        + "".join(rows)
        + "</table>"
    )


def _ops_html(ops: list[tuple[str, str]]) -> str:
    if not ops:
        return ""
    rows = []
    last = len(ops) - 1
    for index, (label, text) in enumerate(ops):
        bg, fg = OPS_BADGES.get(label, ("#0E5A36", "#FFFFFF"))
        margin = "" if index == last else "margin-bottom: 5px;"
        rows.append(
            f'<div style="{margin}">'
            f'<span style="display: inline-block; background-color: {bg}; color: {fg}; font-size: 9.5px; '
            f'font-weight: 800; padding: 1px 6px; border-radius: 3px; text-transform: uppercase; margin-right: 6px;">'
            f"{_escape(label)}</span>{_escape(text)}</div>"
        )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="border-top: 1px solid #E5E7EB; border-bottom: 1px solid #E5E7EB; margin-bottom: 14px;">'
        '<tr><td style="padding: 9px 0; font-size: 12.5px; line-height: 1.45; color: #1F2937;">'
        + "".join(rows)
        + "</td></tr></table>"
    )


def build_alert_email(
    *,
    tenant: dict[str, Any],
    report: dict[str, Any],
    portal_url: str,
    pdf_bytes: bytes | None = None,
    attach_pdf: bool | None = None,
    recipient: str = RECIPIENT_TOKEN,
    recipient_name: str = "",
) -> dict[str, Any]:
    """Return a Resend payload with the Emerald single-screen briefing layout."""
    headlines = [str(item).strip() for item in (report.get("headlines") or []) if str(item).strip()][:3]
    region = str(report.get("region") or "")
    tier = str(report.get("tier") or "")
    report_date = str(report.get("report_date") or "")
    heading = briefing_heading(region, tier)
    product = briefing_product_name(region, tier)
    long_date = _long_date(report_date)
    masthead_date = _masthead_date(report_date)
    label = report_label(report)
    label_html = _escape(label).replace("–", "&ndash;")
    tenant_name = str(tenant.get("name") or "Emerald Solutions")
    from_email = portal_config.from_email_for(tenant)
    bcc_email = portal_config.bcc_email_for(tenant)
    reply_to = portal_config.reply_to_email_for(tenant)
    risk_rating = _risk_rating(report)
    badges = _rating_badges(report)
    window_label = str(report.get("window_label") or "").strip()
    kpis = _kpis(report)
    ops = _ops_strip(report)
    subject = email_subject(region, tier, report_date)
    logo = hero_logo_for(region)
    title_html = f"{_escape(product)} &ndash; {_escape(long_date)}" if long_date else _escape(product)

    risk_html = ""
    if risk_rating:
        risk_html = (
            f'<span style="display: inline-block; background-color: {_risk_badge_color(risk_rating)}; '
            f'color: #FFFFFF; font-size: 10.5px; font-weight: 800; letter-spacing: 0.9px; '
            f'padding: 4px 10px; border-radius: 3px;">{_escape(risk_rating)}</span>'
        )

    date_html = ""
    if masthead_date:
        date_html = (
            '<div style="margin-top: 4px; font-size: 13px; font-weight: 500; color: #6EE7B7; line-height: 1.3;">'
            f"{_escape(masthead_date)}</div>"
        )

    html_body = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title_html}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #F4F6F5; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; color: #111827; -webkit-font-smoothing: antialiased;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: #F4F6F5; padding: 12px 6px;">
    <tr>
      <td align="center">
        <table role="presentation" width="580" cellpadding="0" cellspacing="0" border="0" style="max-width: 580px; width: 100%; background-color: #FFFFFF; border: 1px solid #D6DFDA; border-radius: 6px; overflow: hidden;">

          <!-- Top Accent -->
          <tr>
            <td style="height: 3px; background-color: #10B981; font-size: 0; line-height: 0;">&nbsp;</td>
          </tr>

          <!-- Tight Dark-Emerald Masthead -->
          <tr>
            <td style="background-color: #071A14; padding: 16px 20px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td style="vertical-align: middle;">
                    <img src="cid:emerald-hero-logo" alt="{_escape(logo["alt"])}" width="{int(logo["width"])}" style="display: block; height: auto; border: 0;" />
                  </td>
                  <td align="right" style="vertical-align: middle;">
                    {risk_html}
                  </td>
                </tr>
              </table>

              <div style="margin-top: 10px; font-size: 20px; font-weight: 800; color: #FFFFFF; letter-spacing: -0.3px; line-height: 1.2;">
                {_escape(heading)}
              </div>
              {date_html}
              {_badge_html(badges, window_label)}
            </td>
          </tr>

          {_kpi_html(kpis)}

          <!-- Tight Body -->
          <tr>
            <td style="padding: 16px 20px 10px 20px;">

              <p style="margin: 0 0 8px 0; font-size: 14px; line-height: 1.45; color: #111827;">
                {greeting_html(recipient_name)}
              </p>
              <p style="margin: 0 0 12px 0; font-size: 14px; line-height: 1.45; color: #111827;">
                {attached_html(label_html)}
              </p>

              {_headline_html(headlines)}
              {_ops_html(ops)}

              <p style="margin: 0 0 12px 0; font-size: 14px; line-height: 1.45; color: #111827;">
                Please don't hesitate to contact us for any support needed for your operations.
              </p>
              <p style="margin: 0 0 4px 0; font-size: 14px; color: #111827;">Kind regards,</p>
              <p style="margin: 0 0 4px 0; font-size: 14px; color: #111827;">Dawn</p>
              {SIGNATURE_HTML}

              <!-- Unmonitored Address Notice -->
              <hr style="border: none; border-top: 1px solid #E5E7EB; margin: 12px 0 8px 0;" />
              <p style="font-size: 11px; color: #6B7280; margin: 0 0 4px 0; line-height: 1.4;">
                Please note: <code>riskdesk@emerald-georisk.com</code> is not monitored. Please send any replies directly to <a href="mailto:dmillyard@emerald-solutions.com" style="color: #0E5A36; font-weight: 600;">dmillyard@emerald-solutions.com</a>.
              </p>

            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
    text_lines = [
        subject,
        greeting_text(recipient_name),
        attached_text(label),
        "",
    ]
    for index, line in enumerate(headlines):
        text_lines.append(f"{HEADLINE_BADGES[index][0]}. {line}")
    if ops:
        text_lines.append("")
        for ops_label, text in ops:
            text_lines.append(f"{ops_label}: {text}")
    text_lines.extend(
        [
            "",
            "Please don't hesitate to contact us for any support needed for your operations.",
            "Kind regards,",
            "Dawn",
            "Dawn Millyard",
            "Emerald Solutions Group",
            "dmillyard@emerald-solutions.com",
            "www.emerald-solutions.com",
            "",
            DISCLAIMER,
            "",
            UNMONITORED_FOOTER,
        ]
    )
    payload: dict[str, Any] = {
        "from": from_email,
        "to": [],
        "subject": subject,
        "html": html_body,
        "text": "\n".join(text_lines),
        "inline_assets": inline_email_assets(report),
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
    payload["_hero_logo"] = logo["filename"]
    payload["_title_html"] = title_html
    payload["_product"] = product
    payload["_long_date"] = long_date
    payload["_report_label"] = label
    payload["_recipient_name"] = clean_recipient_name(recipient_name)
    return payload


def send_alert(
    *,
    recipients: list[str],
    payload: dict[str, Any],
    http_post: HttpPost | None = None,
    recipient_names: dict[str, str] | None = None,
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
            "attachments": bool(payload.get("attachments") or payload.get("inline_assets")),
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
    names = {str(key).strip().lower(): clean_recipient_name(value) for key, value in (recipient_names or {}).items()}
    for email in cleaned:
        attachments = list(payload.get("inline_assets") or [])
        attachments.extend(payload.get("attachments") or [])
        recipient_name = names.get(email) or str(payload.get("_recipient_name") or "")
        body = {
            "from": payload["from"],
            "to": [email],
            "subject": payload["subject"],
            "html": personalize_html(payload, email, recipient_name),
            "text": personalize_text(payload, email, recipient_name),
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
