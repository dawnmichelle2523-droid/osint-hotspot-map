"""Tenant catalogue and portal constants for the client intelligence portal.

The first live tenant is Emerald Solutions (`emerald`). Additional clients such
as `georiskglobal` can be added here without changing routing or storage.
"""

from __future__ import annotations

import os
from email.utils import formataddr, parseaddr
from typing import Any

REGIONS = (
    "Syria",
    "Middle East",
    "Saudi Arabia",
    "Iraq",
    "Sudan",
    "Deir ez-Zor",
    "Uganda",
    "Kenya",
    "Ethiopia",
    "Cameroon",
    "Ivory Coast",
    "Senegal",
    "Madagascar",
    "Egypt",
    "Nigeria",
    "Benin",
    "Rwanda",
    "Ukraine",
    "Iran",
    "Israel",
    "Risk Assessments",
    "Other",
)
TIERS = (
    "Daily Brief",
    "Weekly Brief",
    "Monthly Brief",
    "Risk Assessment",
)
STATUSES = ("draft", "held", "published")
CLIENT_VISIBLE_STATUSES = frozenset({"published"})

DEFAULT_FROM_EMAIL = "riskdesk@emerald-georisk.com"
DEFAULT_FROM_NAME = "Emerald Solutions Risk Desk"
SYRIA_FROM_NAME = "Emerald Solutions Syria Risk Desk"
MIDDLE_EAST_FROM_NAME = "Emerald Solutions Middle East Risk Desk"
BRIEF_TIERS = frozenset({"Daily Brief", "Weekly Brief", "Monthly Brief"})
DEFAULT_EMERALD_OPS_EMAIL = "dmillyard@emerald-solutions.com"
DEFAULT_TENANT = "emerald"
MAX_PDF_BYTES = 15 * 1024 * 1024
MAX_COVER_BYTES = 4 * 1024 * 1024
MAX_HEADLINES = 3
# Library files live in private Blob, not in the SQLite snapshot.
# Direct function uploads stay under Vercel's 4.5 MB request limit.
MAX_LIBRARY_BYTES = 32 * 1024 * 1024
LIBRARY_DIRECT_UPLOAD_BYTES = 4 * 1024 * 1024
LIBRARY_CHUNK_BYTES = 3 * 1024 * 1024
LIBRARY_DOWNLOAD_RANGE_BYTES = 3 * 1024 * 1024
LIBRARY_DOC_TYPES = (
    "daily",
    "flash",
    "weekly",
    "monthly",
    "risk assessment",
    "forecast",
    "situation report",
    "proposal",
    "rfq",
    "other",
)
LIBRARY_REGIONS = REGIONS + ("Mali", "Mali & Côte d'Ivoire", "Cuba", "Lebanon", "Geopolitical News")

TENANTS: dict[str, dict[str, Any]] = {
    "emerald": {
        "slug": "emerald",
        "name": "Emerald Solutions",
        "short_name": "Emerald",
        "theme": "#071A14",
        "accent": "#3DDC97",
        "panel": "#0C2A20",
        "ink": "#F4FFF9",
        "muted": "#A7C4B8",
        "hosts": (
            "emerald-georisk.com",
            "www.emerald-georisk.com",
        ),
        "logo_horizontal": "/static/emerald-georiskglobal-dark-horizontal.png",
        "logo_stacked": "/static/emerald-georiskglobal-dark-crest.png",
        "logo_light": "/static/emerald-georiskglobal-light-horizontal.png",
        "from_email": DEFAULT_FROM_EMAIL,
        "bcc_email": DEFAULT_EMERALD_OPS_EMAIL,
        "reply_to_email": DEFAULT_EMERALD_OPS_EMAIL,
        "portal_path": "/portal/emerald",
        "public_origin": "https://emerald-georisk.com",
    },
    "georiskglobal": {
        "slug": "georiskglobal",
        "name": "GeoRiskGlobal",
        "short_name": "GeoRiskGlobal",
        "theme": "#060A13",
        "accent": "#D4AF37",
        "panel": "#0D1424",
        "ink": "#F8FAFC",
        "muted": "#94A3B8",
        "hosts": (),
        "logo_horizontal": "/static/logo-horizontal.png",
        "logo_stacked": "/static/logo.png",
        "from_email": DEFAULT_FROM_EMAIL,
        "bcc_email": "",
        "reply_to_email": "",
        "portal_path": "/portal/georiskglobal",
        "public_origin": "https://georiskglobal.com",
    },
}


def tenant_slugs() -> tuple[str, ...]:
    return tuple(TENANTS)


def get_tenant(slug: str | None) -> dict[str, Any] | None:
    key = (slug or "").strip().lower()
    tenant = TENANTS.get(key)
    return dict(tenant) if tenant else None


def extra_emerald_hosts() -> tuple[str, ...]:
    raw = (os.environ.get("PORTAL_EMERALD_HOSTS") or "").strip()
    if not raw:
        return ()
    return tuple(part.strip().lower() for part in raw.split(",") if part.strip())


def tenant_for_host(host: str | None) -> dict[str, Any] | None:
    hostname = (host or "").split(":")[0].strip().lower()
    if not hostname:
        return None
    emerald_hosts = set(TENANTS["emerald"]["hosts"]) | set(extra_emerald_hosts())
    if hostname in emerald_hosts:
        return get_tenant("emerald")
    for tenant in TENANTS.values():
        if hostname in {item.lower() for item in tenant.get("hosts") or ()}:
            return dict(tenant)
    return None


def normalize_region(value: str | None) -> str | None:
    text = " ".join(str(value or "").split())
    if not text:
        return None
    lookup = {item.lower(): item for item in REGIONS}
    aliases = {
        "deir ezzor": "Deir ez-Zor",
        "deir ez zor": "Deir ez-Zor",
        "deirez-zor": "Deir ez-Zor",
        "dez": "Deir ez-Zor",
        "ksa": "Saudi Arabia",
        "saudi": "Saudi Arabia",
        "me": "Middle East",
        "irq": "Iraq",
        "sdn": "Sudan",
        "ug": "Uganda",
        "ke": "Kenya",
        "kenyan": "Kenya",
        "et": "Ethiopia",
        "ethiopian": "Ethiopia",
        "cm": "Cameroon",
        "cameroonian": "Cameroon",
        "cameroun": "Cameroon",
        "cotedivoire": "Ivory Coast",
        "ci": "Ivory Coast",
        "ivorian": "Ivory Coast",
        "sn": "Senegal",
        "senegalese": "Senegal",
        "sénégal": "Senegal",
        "mg": "Madagascar",
        "malagasy": "Madagascar",
        "eg": "Egypt",
        "egyptian": "Egypt",
        "ng": "Nigeria",
        "nigerian": "Nigeria",
        "bj": "Benin",
        "beninese": "Benin",
        "bénin": "Benin",
        "rw": "Rwanda",
        "rwandan": "Rwanda",
        "rwandese": "Rwanda",
        "ukrainian": "Ukraine",
        "ua": "Ukraine",
        "ukr": "Ukraine",
        "iranian": "Iran",
        "ir": "Iran",
        "irn": "Iran",
        "israeli": "Israel",
        "il": "Israel",
        "isr": "Israel",
        "risk assessment": "Risk Assessments",
        "risk": "Risk Assessments",
    }
    return lookup.get(text.lower()) or aliases.get(text.lower())


def normalize_tier(value: str | None) -> str | None:
    text = " ".join(str(value or "").split())
    if not text:
        return None
    lookup = {item.lower(): item for item in TIERS}
    aliases = {
        "daily": "Daily Brief",
        "weekly": "Weekly Brief",
        "monthly": "Monthly Brief",
        "risk": "Risk Assessment",
        "risk assessment": "Risk Assessment",
        "ra": "Risk Assessment",
    }
    return lookup.get(text.lower()) or aliases.get(text.lower())


def normalize_status(value: str | None, default: str = "draft") -> str:
    text = (value or default).strip().lower()
    if text in {"publish", "published"}:
        return "published"
    if text in {"hold", "held"}:
        return "held"
    if text in STATUSES:
        return text
    return default


def configured_emerald_origin() -> str:
    """Trusted Emerald origin for emailed links. Never derived from Host."""
    emerald = (os.environ.get("PORTAL_EMERALD_ORIGIN") or "").strip().rstrip("/")
    if emerald:
        return emerald
    tenant = get_tenant(DEFAULT_TENANT) or {}
    return str(tenant.get("public_origin") or "https://emerald-georisk.com").rstrip("/")


def public_origin_for(tenant: dict[str, Any] | None, request_origin: str = "") -> str:
    configured = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("PORTAL_PUBLIC_ORIGIN") or "").strip().rstrip("/")
    if tenant and tenant.get("slug") == "emerald":
        emerald = (os.environ.get("PORTAL_EMERALD_ORIGIN") or "").strip().rstrip("/")
        if emerald:
            return emerald
        if request_origin:
            host = request_origin.split("://", 1)[-1].split("/", 1)[0].split(":")[0].lower()
            if tenant_for_host(host):
                return request_origin.rstrip("/")
        return str(tenant.get("public_origin") or "https://emerald-georisk.com")
    if configured:
        return configured
    if request_origin:
        return request_origin.rstrip("/")
    if tenant:
        return str(tenant.get("public_origin") or "").rstrip("/")
    return "https://georiskglobal.com"


def portal_link(tenant_slug: str, request_origin: str = "") -> str:
    tenant = get_tenant(tenant_slug) or get_tenant(DEFAULT_TENANT) or {}
    origin = public_origin_for(tenant, request_origin)
    if tenant.get("slug") == "emerald" and "emerald-georisk.com" in origin:
        return origin.rstrip("/") + "/"
    return origin.rstrip("/") + str(tenant.get("portal_path") or "/portal/emerald")


def _mailbox_address(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    _name, addr = parseaddr(text)
    mailbox = (addr or "").strip()
    if mailbox and "@" in mailbox and " " not in mailbox:
        return mailbox
    if "@" in text and " " not in text and "<" not in text:
        return text
    return ""


def from_email_for(tenant: dict[str, Any] | None) -> str:
    configured = (os.environ.get("FROM_EMAIL") or "").strip()
    if configured:
        return _mailbox_address(configured) or configured
    if tenant and tenant.get("from_email"):
        raw = str(tenant["from_email"])
        return _mailbox_address(raw) or raw
    return DEFAULT_FROM_EMAIL


def clean_from_name(value: object) -> str:
    """Return a display name only. Mailbox overrides in the value are ignored."""
    text = " ".join(str(value or "").split())
    if not text:
        return ""
    name, addr = parseaddr(text)
    if addr and "@" in addr:
        text = " ".join((name or "").split())
    text = text.replace("<", "").replace(">", "").strip()
    return text[:80]


def from_name_for(
    *,
    region: str | None = None,
    tier: str | None = None,
    override: object = None,
) -> str:
    """Sender display name for a briefing/report email."""
    explicit = clean_from_name(override)
    if explicit:
        return explicit
    normalized_region = normalize_region(region) or " ".join(str(region or "").split())
    normalized_tier = normalize_tier(tier) or " ".join(str(tier or "").split())
    if normalized_tier in BRIEF_TIERS:
        if normalized_region == "Syria":
            return SYRIA_FROM_NAME
        if normalized_region == "Middle East":
            return MIDDLE_EAST_FROM_NAME
    return DEFAULT_FROM_NAME


def from_header_for(
    tenant: dict[str, Any] | None,
    *,
    region: str | None = None,
    tier: str | None = None,
    from_name: object = None,
) -> str:
    """RFC From header for outgoing briefing/report emails."""
    mailbox = _mailbox_address(from_email_for(tenant)) or DEFAULT_FROM_EMAIL
    display_name = from_name_for(region=region, tier=tier, override=from_name)
    return formataddr((display_name, mailbox))


def _clean_email(value: object) -> str:
    text = str(value or "").strip()
    if "@" not in text or " " in text:
        return ""
    return text


def _resolved_ops_email(
    *,
    override: object,
    env_name: str,
    tenant: dict[str, Any] | None,
    tenant_key: str,
) -> str:
    # Outgoing BCC / Reply-To stay locked to env vars, then the Emerald default.
    env_value = os.environ.get(env_name)
    if env_value is not None and str(env_value).strip():
        return _clean_email(env_value)
    if tenant and tenant.get("slug") == "emerald":
        return DEFAULT_EMERALD_OPS_EMAIL
    if tenant and tenant.get(tenant_key):
        return _clean_email(tenant.get(tenant_key))
    chosen = _clean_email(override)
    return chosen


def bcc_email_for(tenant: dict[str, Any] | None, override: object = None) -> str:
    return _resolved_ops_email(
        override=override,
        env_name="BCC_EMAIL",
        tenant=tenant,
        tenant_key="bcc_email",
    )


def reply_to_email_for(tenant: dict[str, Any] | None, override: object = None) -> str:
    return _resolved_ops_email(
        override=override,
        env_name="REPLY_TO_EMAIL",
        tenant=tenant,
        tenant_key="reply_to_email",
    )
