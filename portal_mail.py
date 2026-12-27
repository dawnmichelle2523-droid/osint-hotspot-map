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
from io import BytesIO
from pathlib import Path
from typing import Any, Callable

import requests

import portal_config

RESEND_URL = "https://api.resend.com/emails"
HttpPost = Callable[..., Any]
ROOT = Path(__file__).resolve().parent
PORTAL_ASSET_DIR = ROOT / "static" / "portal"
EMAIL_ASSET_DIR = PORTAL_ASSET_DIR / "email"
RISK_ACCENTS = {
    "Severe": ("#111827", "#111827"),
    "High": ("#B91C1C", "#991B1B"),
    "Moderate": ("#D97706", "#B45309"),
    "Low": ("#16A34A", "#166534"),
}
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
COVER_CID = "report-cover-p1"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
COVER_DISPLAY_WIDTH = 592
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


def is_syria_region(region: str) -> bool:
    return str(region or "").strip().lower() == "syria"


def hero_logo_for(region: str) -> dict[str, Any]:
    if is_syria_region(region):
        return {
            "path": EMAIL_ASSET_DIR / "emerald-solutions-syria-logo-dark.png",
            "filename": "emerald-solutions-syria-logo-dark.png",
            "alt": "Emerald Solutions Syria",
            "width": 82,
            "height": 78,
            "style": "display:block;height:78px;width:82px;border:0;",
        }
    return {
        "path": PORTAL_ASSET_DIR / "emerald-solutions-group-logo-dark-horizontal.png",
        "filename": "emerald-solutions-group-logo-dark-horizontal.png",
        "alt": "Emerald Solutions Group",
        "width": 168,
        "height": None,
        "style": "display:block;height:auto;border:0;",
    }


def _risk_rating(report: dict[str, Any]) -> str:
    return str(report.get("risk_rating") or "").strip()


def _normalize_risk(label: str) -> str:
    text = " ".join(str(label or "").split())
    if not text:
        return ""
    upper = text.upper().replace("_", " ")
    if upper.endswith(" RISK"):
        upper = upper[: -len(" RISK")].strip()
    aliases = {"MED": "MODERATE", "MEDIUM": "MODERATE", "EXTREME": "SEVERE"}
    key = aliases.get(upper, upper)
    mapping = {"SEVERE": "Severe", "HIGH": "High", "MODERATE": "Moderate", "LOW": "Low"}
    return mapping.get(key, text[:1].upper() + text[1:].lower() if text else "")


def _title_badge(label: str) -> str:
    parts = []
    for word in str(label or "").split():
        if word.isdigit():
            parts.append(word)
        elif word:
            parts.append(word[:1].upper() + word[1:].lower())
    return " ".join(parts)


def _rating_badges(report: dict[str, Any]) -> list[str]:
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
        else:
            label = str(item or "").strip()
        titled = _title_badge(label)
        if titled:
            badges.append(titled)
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
    for item in raw[:4]:
        if isinstance(item, dict):
            label = str(item.get("label") or item.get("name") or "").strip()
            value = str(item.get("value") or item.get("count") or "").strip()
        else:
            label, value = "", str(item).strip()
        if label or value:
            items.append({"label": label, "value": value})
    return items


def _kpi_total_phrase(item: dict[str, str]) -> str:
    value = str(item.get("value") or "").strip()
    label = str(item.get("label") or "").strip()
    if "(" in label:
        label = label.split("(", 1)[0].strip()
    label_l = " ".join(label.lower().split())
    if "incident" in label_l:
        phrase = "incidents logged"
    else:
        phrase = label_l
    return " ".join(part for part in (value, phrase) if part)


def _window_total(window_label: str) -> str:
    text = " ".join(str(window_label or "").split())
    if " · " in text:
        text = text.split(" · ", 1)[0].strip()
    return text


def _split_headline(line: str) -> tuple[str, str] | None:
    text = str(line or "").strip()
    best: tuple[int, str] | None = None
    for separator in (": ", " — ", " – ", " - ", ":"):
        index = text.find(separator)
        if index > 0 and (best is None or index < best[0]):
            best = (index, separator)
    if best is None:
        return None
    index, separator = best
    lead = text[:index].strip()
    rest = text[index + len(separator) :].strip()
    if lead and rest:
        return lead, rest
    return None


def _format_headline_html(line: str) -> str:
    split = _split_headline(line)
    if not split:
        return _escape(line)
    lead, rest = split
    return f"<strong>{_escape(lead)} -</strong> {_escape(rest)}"


def _format_headline_text(line: str) -> str:
    split = _split_headline(line)
    if not split:
        return str(line or "").strip()
    lead, rest = split
    return f"{lead} - {rest}"


def _hyphenate_labels(value: str) -> str:
    text = " ".join(str(value or "").split())
    text = text.replace(" — ", " - ").replace(" – ", " - ").replace(": ", " - ")
    return text


def _sentence(value: str) -> str:
    text = _hyphenate_labels(value).strip()
    if not text:
        return ""
    if text[-1] not in ".!?":
        text += "."
    return text


def quick_context_copy(report: dict[str, Any], headlines: list[str]) -> str:
    provided = str(report.get("quick_context") or report.get("summary") or "").strip()
    if provided:
        return _hyphenate_labels(provided)
    sentences = [_sentence(_format_headline_text(line)) for line in headlines[:2] if str(line).strip()]
    return " ".join(item for item in sentences if item)


def _inline_file(path: Path, cid: str) -> dict[str, str] | None:
    if not path.is_file():
        return None
    return {
        "filename": path.name,
        "content": base64.b64encode(path.read_bytes()).decode("ascii"),
        "content_id": cid,
    }


def _strip_data_url(value: str) -> tuple[str, str]:
    text = (value or "").strip()
    mime = ""
    if text.lower().startswith("data:") and "," in text:
        header, text = text.split(",", 1)
        mime = header[5:].split(";", 1)[0].strip().lower()
    return text, mime


def detect_cover_mime(payload: bytes) -> str:
    if payload.startswith(PNG_MAGIC):
        return "image/png"
    if payload.startswith(JPEG_MAGIC):
        return "image/jpeg"
    return ""


def decode_cover_image(value: object, mime: object = "") -> tuple[bytes, str] | None:
    if isinstance(value, (bytes, bytearray)):
        payload = bytes(value)
        detected = detect_cover_mime(payload)
        return (payload, detected) if payload and detected else None
    text, _data_mime = _strip_data_url(str(value or ""))
    if not text:
        return None
    try:
        payload = base64.b64decode(text, validate=False)
    except Exception:
        return None
    detected = detect_cover_mime(payload)
    if not payload or not detected:
        return None
    declared = str(mime or "").strip().lower()
    if declared == "image/jpg":
        declared = "image/jpeg"
    if declared and declared != detected:
        return None
    return payload, detected


def render_pdf_cover(pdf_bytes: bytes | None) -> tuple[bytes, str] | None:
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        return None
    try:
        import pypdfium2 as pdfium
        from PIL import Image
    except ImportError:
        return None
    document = None
    try:
        document = pdfium.PdfDocument(pdf_bytes)
        if len(document) < 1:
            return None
        page = document[0]
        width = float(page.get_width() or 0) or 595.0
        scale = max(2.0, (COVER_DISPLAY_WIDTH * 2) / width)
        bitmap = page.render(scale=scale)
        image = bitmap.to_pil()
        if image.mode not in {"RGB", "L"}:
            image = image.convert("RGB")
        elif image.mode == "L":
            image = image.convert("RGB")
        if image.width > COVER_DISPLAY_WIDTH * 3:
            ratio = (COVER_DISPLAY_WIDTH * 3) / float(image.width)
            image = image.resize(
                (COVER_DISPLAY_WIDTH * 3, max(1, int(image.height * ratio))),
                Image.Resampling.LANCZOS,
            )
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=90, optimize=True)
        payload = buffer.getvalue()
        if not payload.startswith(JPEG_MAGIC):
            return None
        return payload, "image/jpeg"
    except Exception:
        return None
    finally:
        if document is not None:
            try:
                document.close()
            except Exception:
                pass


def resolve_cover_image(
    report: dict[str, Any] | None = None,
    pdf_bytes: bytes | None = None,
) -> tuple[bytes, str] | None:
    report = report or {}
    decoded = decode_cover_image(report.get("cover_image_base64"), report.get("cover_image_mime"))
    if decoded:
        payload, mime = decoded
        if len(payload) <= portal_config.MAX_COVER_BYTES:
            return payload, mime
        return None
    raw = report.get("cover_image_bytes")
    if isinstance(raw, (bytes, bytearray)):
        decoded = decode_cover_image(bytes(raw), report.get("cover_image_mime"))
        if decoded and len(decoded[0]) <= portal_config.MAX_COVER_BYTES:
            return decoded
    return render_pdf_cover(pdf_bytes)


def cover_filename(mime: str) -> str:
    return "report-cover-p1.png" if mime == "image/png" else "report-cover-p1.jpg"


def inline_email_assets(
    report: dict[str, Any] | None = None,
    cover: tuple[bytes, str] | None = None,
) -> list[dict[str, str]]:
    region = str((report or {}).get("region") or "")
    assets: list[dict[str, str] | None] = []
    if not is_syria_region(region):
        logo = hero_logo_for(region)
        assets.append(_inline_file(logo["path"], "emerald-hero-logo"))
    assets.extend(
        [
            _inline_file(EMAIL_ASSET_DIR / "emerald-logo-sig.png", "emerald-sig-logo"),
            _inline_file(EMAIL_ASSET_DIR / "icon-mail.png", "emerald-sig-mail"),
            _inline_file(EMAIL_ASSET_DIR / "icon-globe.png", "emerald-sig-globe"),
            _inline_file(EMAIL_ASSET_DIR / "social-icons.png", "emerald-sig-social"),
        ]
    )
    if cover:
        payload, mime = cover
        assets.append(
            {
                "filename": cover_filename(mime),
                "content": base64.b64encode(payload).decode("ascii"),
                "content_id": COVER_CID,
            }
        )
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


WELLBEING_LINE = "We hope you and the team are all keeping well."


def greeting_html(name: str) -> str:
    cleaned = clean_recipient_name(name)
    display = _escape(cleaned) if cleaned else "Subscriber"
    return f"Dear {display},"


def greeting_text(name: str) -> str:
    cleaned = clean_recipient_name(name)
    display = cleaned if cleaned else "Subscriber"
    return f"Dear {display},"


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


def _summary_lines(
    risk: str,
    badges: list[str],
    kpis: list[dict[str, str]],
    window_label: str,
) -> tuple[str, str]:
    line1_parts = []
    if risk:
        line1_parts.append(f"Overall Country Risk - {risk}")
    badge_text = ", ".join(badges)
    if badge_text:
        if line1_parts:
            line1_parts.append(badge_text)
            line1 = " | ".join(line1_parts)
        else:
            line1 = badge_text
    else:
        line1 = line1_parts[0] if line1_parts else ""
    totals = [_kpi_total_phrase(item) for item in kpis]
    window = _window_total(window_label)
    if window:
        totals.append(window)
    line2 = " | ".join(part for part in totals if part)
    return line1, line2


def _summary_html(risk: str, line1: str, line2: str) -> str:
    if not line1 and not line2:
        return ""
    border, text_color = RISK_ACCENTS.get(risk, ("#B91C1C", "#991B1B"))
    rows = []
    if line1:
        if risk and line1.startswith(f"Overall Country Risk - {risk}"):
            rest = line1[len(f"Overall Country Risk - {risk}") :]
            heading = (
                f'<strong style="color: {text_color};">Overall Country Risk - {_escape(risk)}</strong>'
                f"{_escape(rest)}"
            )
        else:
            heading = _escape(line1)
        rows.append(
            f'<div style="font-size: 14px; line-height: 1.45; color: #111827;">{heading}</div>'
        )
    if line2:
        margin = "margin-top: 2px;" if line1 else ""
        rows.append(
            f'<div style="{margin}font-size: 13px; line-height: 1.45; color: #4B5563;">{_escape(line2)}</div>'
        )
    return (
        f'<div style="border-left: 3px solid {border}; background: #fafafa; padding: 10px 14px; margin: 0 0 14px 0;">'
        + "".join(rows)
        + "</div>"
    )


def _key_points_html(headlines: list[str]) -> str:
    if not headlines:
        return ""
    items = "".join(
        f'<li style="margin: 0 0 6px 0;">{_format_headline_html(line)}</li>' for line in headlines
    )
    return (
        '<div style="font-size: 11.5px; font-weight: 700; letter-spacing: 0.6px; color: #0E5A36; margin: 0 0 8px 0;">'
        "KEY POINTS</div>"
        '<ul style="margin: 0 0 14px 18px; padding: 0; font-size: 14px; line-height: 1.45; color: #111827;">'
        + items
        + "</ul>"
    )


def _movement_html(movement: str) -> str:
    text = str(movement or "").strip()
    if not text:
        return ""
    return (
        '<p style="margin: 0 0 12px 0; font-size: 14px; line-height: 1.45; color: #111827;">'
        f"<strong>Movement -</strong> {_escape(text)}</p>"
    )


def _cover_html() -> str:
    return (
        '<div style="border:1px solid #16362b;border-radius:6px;overflow:hidden;margin:0 0 14px 0;">'
        f'<img src="cid:{COVER_CID}" alt="Report cover" width="{COVER_DISPLAY_WIDTH}" '
        f'style="display:block;width:100%;max-width:{COVER_DISPLAY_WIDTH}px;height:auto;border:0;" />'
        "</div>"
    )


def _quick_context_html(risk: str, context: str, movement: str) -> str:
    rows = [
        '<div style="font-size: 11.5px; font-weight: 700; letter-spacing: 0.6px; color: #0E5A36; margin: 0 0 8px 0;">'
        "QUICK CONTEXT</div>"
    ]
    if risk:
        rows.append(
            '<div style="font-size: 14px; line-height: 1.45; color: #111827;">'
            f"<strong>Overall Country Risk - {_escape(risk)}</strong></div>"
        )
    if context:
        margin = "margin-top: 4px;" if risk else ""
        rows.append(
            f'<div style="{margin}font-size: 14px; line-height: 1.45; color: #111827;">{_escape(context)}</div>'
        )
    if movement:
        margin = "margin-top: 6px;" if risk or context else ""
        rows.append(
            f'<div style="{margin}font-size: 14px; line-height: 1.45; color: #111827;">'
            f"<strong>Movement -</strong> {_escape(movement)}</div>"
        )
    return (
        '<div style="border-left:3px solid #1f6f54;background:#f6faf8;padding:12px 15px;margin:0 0 14px 0;">'
        + "".join(rows)
        + "</div>"
    )


def _hero_img_html(logo: dict[str, Any]) -> str:
    size_attrs = f'width="{int(logo["width"])}"'
    if logo.get("height"):
        size_attrs = f'height="{int(logo["height"])}" width="{int(logo["width"])}"'
    return (
        f'<img src="cid:emerald-hero-logo" alt="{_escape(logo["alt"])}" {size_attrs} '
        f'style="{_escape(logo["style"])}" />'
    )


def _masthead_html(logo: dict[str, Any], heading: str, date_html: str, pad: str) -> str:
    return f"""          <!-- Tight Dark-Emerald Masthead -->
          <tr>
            <td style="background-color: #071A14; padding: {pad}; border-bottom: 3px solid #15803D;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td style="vertical-align: middle;">
                    {_hero_img_html(logo)}
                  </td>
                  <td align="right" style="vertical-align: middle;">
                    <div style="font-size: 16px; font-weight: 700; color: #FFFFFF; line-height: 1.25;">
                      {_escape(heading)}
                    </div>
                    {date_html}
                  </td>
                </tr>
              </table>
            </td>
          </tr>
"""


def build_alert_email(
    *,
    tenant: dict[str, Any],
    report: dict[str, Any],
    portal_url: str,
    pdf_bytes: bytes | None = None,
    attach_pdf: bool | None = None,
    recipient: str = RECIPIENT_TOKEN,
    recipient_name: str = "",
    from_name: str = "",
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
    from_email = portal_config.from_header_for(
        tenant,
        region=region,
        tier=tier,
        from_name=from_name or report.get("fromName") or report.get("from_name"),
    )
    bcc_email = portal_config.bcc_email_for(tenant)
    reply_to = portal_config.reply_to_email_for(tenant)
    risk = _normalize_risk(_risk_rating(report))
    badges = _rating_badges(report)
    window_label = str(report.get("window_label") or "").strip()
    kpis = _kpis(report)
    movement = str(report.get("movement") or "").strip()
    line1, line2 = _summary_lines(risk, badges, kpis, window_label)
    subject = email_subject(region, tier, report_date)
    syria_report = is_syria_region(region)
    logo = hero_logo_for(region)
    title_html = f"{_escape(product)} &ndash; {_escape(long_date)}" if long_date else _escape(product)
    cover = resolve_cover_image(report, pdf_bytes)
    context = quick_context_copy(report, headlines)
    card_width = 640 if cover else 580
    body_pad = "16px 24px 10px 24px" if cover else "16px 26px 10px 26px"
    masthead_pad = "14px 24px" if cover else "14px 26px"

    date_html = ""
    if masthead_date:
        date_html = (
            '<div style="margin-top: 4px; font-size: 13px; font-weight: 500; color: #6EE7B7; line-height: 1.3;">'
            f"{_escape(masthead_date)}</div>"
        )
    masthead_html = "" if syria_report else _masthead_html(logo, heading, date_html, masthead_pad)

    if cover:
        briefing_html = _cover_html() + _quick_context_html(risk, context, movement)
    else:
        briefing_html = (
            _summary_html(risk, line1, line2) + _key_points_html(headlines) + _movement_html(movement)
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
        <table role="presentation" width="{card_width}" cellpadding="0" cellspacing="0" border="0" style="max-width: {card_width}px; width: 100%; background-color: #FFFFFF; border: 1px solid #D6DFDA; border-radius: 6px; overflow: hidden;">
{masthead_html}
          <!-- Tight Body -->
          <tr>
            <td style="padding: {body_pad};">

              <p style="margin: 0 0 14px 0; font-size: 14px; line-height: 1.45; color: #111827;">
                {greeting_html(recipient_name)}
              </p>
              <p style="margin: 0 0 14px 0; font-size: 14px; line-height: 1.45; color: #111827;">
                {WELLBEING_LINE}
              </p>
              <p style="margin: 0 0 14px 0; font-size: 14px; line-height: 1.45; color: #111827;">
                {attached_html(label_html)}
              </p>

              {briefing_html}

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
        greeting_text(recipient_name),
        "",
        WELLBEING_LINE,
        "",
        attached_text(label),
        "",
    ]
    if cover:
        text_lines.append("QUICK CONTEXT")
        if risk:
            text_lines.append(f"Overall Country Risk - {risk}")
        if context:
            text_lines.append(context)
        if movement:
            text_lines.append(f"Movement - {movement}")
        text_lines.append("")
    else:
        if line1:
            text_lines.append(line1)
        if line2:
            text_lines.append(line2)
        if line1 or line2:
            text_lines.append("")
        if headlines:
            text_lines.append("KEY POINTS")
            for line in headlines:
                text_lines.append(f"- {_format_headline_text(line)}")
            text_lines.append("")
        if movement:
            text_lines.append(f"Movement - {movement}")
            text_lines.append("")
    text_lines.extend(
        [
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
        "inline_assets": inline_email_assets(report, cover),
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
    payload["_hero_logo"] = "" if syria_report else logo["filename"]
    payload["_title_html"] = title_html
    payload["_product"] = product
    payload["_long_date"] = long_date
    payload["_report_label"] = label
    payload["_recipient_name"] = clean_recipient_name(recipient_name)
    return payload


def _resend_id_from_response(response: Any) -> str:
    text = ""
    try:
        text = str(getattr(response, "text", "") or "")
    except Exception:
        text = ""
    payload: Any = None
    json_loader = getattr(response, "json", None)
    if callable(json_loader):
        try:
            payload = json_loader()
        except Exception:
            payload = None
    if payload is None and text:
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = None
    if isinstance(payload, dict):
        return str(payload.get("id") or "").strip()
    return ""


def send_password_reset(
    *,
    recipient: str,
    reset_url: str,
    http_post: HttpPost | None = None,
) -> dict[str, Any]:
    """Send a one-time password link. Never BCC, never log the token or URL."""
    email = str(recipient or "").strip()
    result = {"ok": False, "dry_run": not resend_configured(), "error": ""}
    if not email or "@" not in email or not reset_url:
        result["error"] = "missing recipient"
        return result
    tenant = portal_config.get_tenant(portal_config.DEFAULT_TENANT)
    from_header = portal_config.from_header_for(tenant)
    subject = "Set your Emerald Solutions portal password"
    text = (
        "A password reset was requested for the Emerald Solutions portal administrator account.\n\n"
        "Open this one-time link to choose a new password. It expires in 30 minutes:\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can ignore this message. The current password will stay the same.\n"
    )
    html_body = (
        "<p>A password reset was requested for the Emerald Solutions portal administrator account.</p>"
        "<p>Open this one-time link to choose a new password. It expires in 30 minutes:</p>"
        f'<p><a href="{html.escape(reset_url, quote=True)}">{html.escape(reset_url)}</a></p>'
        "<p>If you did not request this, you can ignore this message. The current password will stay the same.</p>"
    )
    if not resend_configured():
        print("Portal password reset dry-run: RESEND_API_KEY is unset. The message was not sent.")
        result["ok"] = True
        return result
    poster = http_post or requests.post
    api_key = (os.environ.get("RESEND_API_KEY") or "").strip()
    body = {
        "from": from_header,
        "to": [email],
        "subject": subject,
        "html": html_body,
        "text": text,
    }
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
            result["ok"] = True
            return result
        result["error"] = f"HTTP {status}"
        print(f"Portal password reset email was not sent: HTTP {status}.")
        return result
    except Exception as exc:
        result["error"] = exc.__class__.__name__
        print(f"Portal password reset email was not sent: {exc.__class__.__name__}.")
        return result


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
    names = {str(key).strip().lower(): clean_recipient_name(value) for key, value in (recipient_names or {}).items()}
    result = {
        "ok": True,
        "dry_run": not resend_configured(),
        "attempted": len(cleaned),
        "delivered": 0,
        "failed": 0,
        "recipients": cleaned,
        "errors": [],
        "results": [],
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
        result["results"] = [
            {
                "email": email,
                "name": names.get(email) or "",
                "status": "pending",
                "resend_id": "",
                "error": "RESEND_API_KEY is unset",
            }
            for email in cleaned
        ]
        return result
    poster = http_post or requests.post
    api_key = (os.environ.get("RESEND_API_KEY") or "").strip()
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
        outcome = {
            "email": email,
            "name": recipient_name,
            "status": "failed",
            "resend_id": "",
            "error": "",
        }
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
                outcome["status"] = "sent"
                outcome["resend_id"] = _resend_id_from_response(response)
            else:
                result["failed"] += 1
                snippet = ""
                try:
                    snippet = str(getattr(response, "text", "") or "")[:180]
                except Exception:
                    snippet = ""
                error = f"HTTP {status} {snippet}".strip()
                outcome["error"] = error
                result["errors"].append(f"{email}: {error}".strip())
        except Exception as exc:
            result["failed"] += 1
            outcome["error"] = exc.__class__.__name__
            result["errors"].append(f"{email}: {exc.__class__.__name__}")
        result["results"].append(outcome)
    result["ok"] = result["failed"] == 0
    return result
