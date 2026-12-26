"""Tenant configuration for the client intelligence portal."""

from __future__ import annotations

import os
from dataclasses import dataclass


REGIONS = (
    "Syria",
    "Middle East",
    "Saudi Arabia",
    "Iraq",
    "Sudan",
    "Deir ez-Zor",
    "Risk Assessments",
    "Other",
)
TIERS = (
    "Daily Brief",
    "Weekly Brief",
    "Monthly Brief",
    "Risk Assessment",
)
STATUSES = ("draft", "published", "held")

_REGION_ALIASES = {
    "syria": "Syria",
    "middle east": "Middle East",
    "middle-east": "Middle East",
    "saudi arabia": "Saudi Arabia",
    "saudi": "Saudi Arabia",
    "ksa": "Saudi Arabia",
    "iraq": "Iraq",
    "sudan": "Sudan",
    "deir ez-zor": "Deir ez-Zor",
    "deir ezzor": "Deir ez-Zor",
    "deir ez zor": "Deir ez-Zor",
    "deirez-zor": "Deir ez-Zor",
    "risk assessments": "Risk Assessments",
    "risk assessment": "Risk Assessments",
    "risk-assessments": "Risk Assessments",
    "other": "Other",
}
_TIER_ALIASES = {
    "daily brief": "Daily Brief",
    "daily": "Daily Brief",
    "daily-brief": "Daily Brief",
    "weekly brief": "Weekly Brief",
    "weekly": "Weekly Brief",
    "weekly-brief": "Weekly Brief",
    "monthly brief": "Monthly Brief",
    "monthly": "Monthly Brief",
    "monthly-brief": "Monthly Brief",
    "risk assessment": "Risk Assessment",
    "risk-assessment": "Risk Assessment",
    "risk assessments": "Risk Assessment",
}


@dataclass(frozen=True)
class Tenant:
    slug: str
    name: str
    short_name: str
    theme_bg: str
    theme_panel: str
    theme_accent: str
    theme_line: str
    logo_horizontal: str
    logo_stacked: str
    hosts: tuple[str, ...]
    from_email_default: str
    portal_origin_default: str
    public: bool = True


TENANTS: dict[str, Tenant] = {
    "emerald": Tenant(
        slug="emerald",
        name="Emerald Solutions Group",
        short_name="Emerald Solutions",
        theme_bg="#071A14",
        theme_panel="#0C241C",
        theme_accent="#3DDC97",
        theme_line="#1B3D32",
        logo_horizontal="/static/portal/emerald-solutions-group-logo-dark-horizontal.png",
        logo_stacked="/static/portal/emerald-solutions-group-logo-dark.png",
        hosts=("emerald-georisk.com", "www.emerald-georisk.com"),
        from_email_default="riskdesk@emerald-georisk.com",
        portal_origin_default="https://emerald-georisk.com",
    ),
    "georiskglobal": Tenant(
        slug="georiskglobal",
        name="GeoRiskGlobal",
        short_name="GeoRiskGlobal",
        theme_bg="#060A13",
        theme_panel="#0D1424",
        theme_accent="#D4AF37",
        theme_line="#1E293B",
        logo_horizontal="/static/logo-horizontal.png",
        logo_stacked="/static/logo.png",
        hosts=(),
        from_email_default="riskdesk@georiskglobal.com",
        portal_origin_default="https://georiskglobal.com",
        public=True,
    ),
}


def _host_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for tenant in TENANTS.values():
        for host in tenant.hosts:
            mapping[host.lower()] = tenant.slug
    extra = (os.environ.get("PORTAL_HOST_MAP") or "").strip()
    if extra:
        for item in extra.split(","):
            host, _, slug = item.partition(":")
            host = host.strip().lower()
            slug = slug.strip().lower()
            if host and slug in TENANTS:
                mapping[host] = slug
    return mapping


def normalize_host(host: str | None) -> str:
    value = (host or "").split(",")[0].strip().lower()
    if value.startswith("["):
        return value
    return value.split(":")[0]


def tenant_for_host(host: str | None) -> Tenant | None:
    slug = _host_map().get(normalize_host(host))
    return TENANTS.get(slug) if slug else None


def get_tenant(slug: str | None) -> Tenant | None:
    if not slug:
        return None
    return TENANTS.get(slug.strip().lower())


def normalize_region(value: object) -> str | None:
    text = " ".join(str(value or "").split())
    if not text:
        return None
    if text in REGIONS:
        return text
    return _REGION_ALIASES.get(text.lower())


def normalize_tier(value: object) -> str | None:
    text = " ".join(str(value or "").split())
    if not text:
        return None
    if text in TIERS:
        return text
    return _TIER_ALIASES.get(text.lower())


def normalize_status(value: object, default: str = "draft") -> str:
    text = str(value or default).strip().lower()
    if text in {"publish", "published"}:
        return "published"
    if text in {"hold", "held"}:
        return "held"
    if text in STATUSES:
        return text
    return default


def is_portal_path(path: str | None, host: str | None = None) -> bool:
    value = path or "/"
    if value.startswith("/static/portal/"):
        return True
    if value.startswith("/portal"):
        return True
    if value.startswith("/api/v1/reports") or value.startswith("/api/portal"):
        return True
    if value in {"/admin", "/emerald", "/georiskglobal"}:
        return True
    if value.startswith("/admin/") or value.startswith("/emerald/") or value.startswith("/georiskglobal/"):
        return True
    tenant = tenant_for_host(host)
    if tenant and value in {"/", "/signin", "/library"}:
        return True
    return False
