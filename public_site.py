"""Public Emerald GeoRiskGlobal pages.

This module is the public side of emerald-georisk.com. It has its own layout,
header, and footer. It does not use the staff or client portal templates.
Later public pages, such as About, Services, and Contact, should be added here
and rendered through render_public_page.
"""

from __future__ import annotations

import html
from typing import Any

from flask import Response, request

import portal_auth

PUBLIC_DIR_PREFIX = "/static/coming-soon/"
PUBLIC_PATHS = {"/", "/sitemap.xml"}
COMING_SOON_TITLE = "Emerald Solutions Group - Emerald GeoRiskGlobal Risk Intelligence - Coming soon"
COMING_SOON_DESCRIPTION = (
    "Risk intelligence with a real human analyst behind every brief. "
    "Emerald GeoRiskGlobal is coming soon in 2027."
)
SHARE_IMAGE = "https://emerald-georisk.com/static/coming-soon/share.png"


def request_host(host: str | None = None) -> str:
    value = host if host is not None else (request.host or "")
    return value.split(":")[0].strip().lower()


def is_public_host(host: str | None = None) -> bool:
    """Public pages are served on the Emerald domain and on its Vercel previews."""
    name = request_host(host)
    if name in {"emerald-georisk.com", "www.emerald-georisk.com"}:
        return True
    return name.endswith(".vercel.app") and "emerald-georisk-portal" in name


def is_public_request(path: str | None = None, host: str | None = None) -> bool:
    if not is_public_host(host):
        return False
    value = path if path is not None else (request.path or "/")
    return value in PUBLIC_PATHS or value.startswith(PUBLIC_DIR_PREFIX)


def is_indexable_public_page(path: str | None = None, host: str | None = None) -> bool:
    if not is_public_host(host):
        return False
    value = path if path is not None else (request.path or "/")
    return value == "/"


def signed_in_destination(user: dict[str, Any] | None) -> str:
    if not user:
        return "/portal/login"
    if portal_auth.can_open_operations_room(user):
        return "/operations"
    if portal_auth.is_syria_only_viewer(user):
        return "/syria"
    if portal_auth.is_middle_east_only_viewer(user):
        return "/middle-east"
    if portal_auth.is_ksa_only_viewer(user):
        return "/ksa"
    if portal_auth.is_iraq_only_viewer(user):
        return "/iraq"
    return "/portal/login"


def _bridge_markup(user: dict[str, Any] | None) -> str:
    if user:
        href = html.escape(signed_in_destination(user), quote=True)
        return f'<a class="public-bridge" href="{href}">Go to the Operations Room</a>'
    return '<a class="public-bridge" href="/portal/login">Staff and client sign-in</a>'


def render_public_page(
    *,
    title: str,
    description: str,
    body: str,
    user: dict[str, Any] | None = None,
) -> Response:
    """Wrap a public page in the shared public layout."""
    safe_title = html.escape(title)
    safe_description = html.escape(description, quote=True)
    markup = f"""<!DOCTYPE html>
<html lang="en-GB">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{safe_title}</title>
  <meta name="description" content="{safe_description}">
  <meta name="robots" content="index, follow">
  <link rel="canonical" href="https://emerald-georisk.com/">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="Emerald Solutions Group">
  <meta property="og:title" content="{safe_title}">
  <meta property="og:description" content="{safe_description}">
  <meta property="og:url" content="https://emerald-georisk.com/">
  <meta property="og:image" content="{SHARE_IMAGE}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{safe_title}">
  <meta name="twitter:description" content="{safe_description}">
  <meta name="twitter:image" content="{SHARE_IMAGE}">
  <link rel="icon" href="/static/coming-soon/brand/favicon.ico?v=1" sizes="any">
  <link rel="icon" type="image/png" href="/static/coming-soon/brand/favicon-32x32.png?v=1">
  <link rel="apple-touch-icon" href="/static/coming-soon/brand/apple-touch-icon.png?v=1">
  <link rel="preload" href="/static/portal/fonts/inter-latin-400.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="/static/portal/fonts/playfair-display-latin-500.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="/static/coming-soon/public.css">
</head>
<body class="public-site">
  <a class="public-skip" href="#public-main">Skip to content</a>
  <header class="public-header">
    <div class="public-brand">
      <img class="public-logo" src="/static/coming-soon/brand/esg-logo-light.png" width="1707" height="460" alt="Emerald Solutions Group">
      <div class="public-powered">
        <span>Powered by</span>
        <img src="/static/emerald-georiskglobal-light-horizontal.png" width="1113" height="342" alt="Emerald GeoRiskGlobal">
      </div>
    </div>
  </header>
  <main id="public-main" class="public-main">
    {body}
  </main>
  <footer class="public-footer">
    <div class="public-brand">
      <img class="public-logo-dark" src="/static/coming-soon/brand/esg-logo-dark.png" width="1707" height="460" alt="Emerald Solutions Group">
      <div class="public-powered">
        <span>Powered by</span>
        <img src="/static/emerald-georiskglobal-dark-horizontal.png" width="1113" height="342" alt="Emerald GeoRiskGlobal">
      </div>
    </div>
    <p><a href="mailto:riskdesk@emerald-georisk.com">riskdesk@emerald-georisk.com</a></p>
    <p>{_bridge_markup(user)}</p>
  </footer>
</body>
</html>
"""
    response = Response(markup, mimetype="text/html; charset=utf-8")
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Public-Page"] = "1"
    return response


def coming_soon_body() -> str:
    return """
    <section class="public-hero">
      <div class="public-hero-copy">
        <p class="public-kicker">Coming soon - 2027</p>
        <h1>Risk Intelligence</h1>
        <p class="public-strap">Risk intelligence with a real human analyst behind every brief</p>
        <p class="public-lead">Emerald GeoRiskGlobal is Emerald Solutions Group's own Risk Intelligence platform. The team has been working behind the scenes, and the platform is coming soon in 2027.</p>
        <p>It is being prepared for daily, weekly and monthly security briefs, country threat and risk assessments, a live incident map, and journey and crisis management support, aligned with ISO 31000 and ISO 31030.</p>
        <p class="public-actions">
          <a class="public-button" href="mailto:riskdesk@emerald-georisk.com?subject=Emerald%20GeoRiskGlobal%20-%20Register%20interest">Register interest</a>
        </p>
      </div>
      <div class="public-motif" aria-hidden="true">
        <svg viewBox="0 0 420 320" role="presentation">
          <rect width="420" height="320" fill="#071A14"></rect>
          <g fill="none" stroke="rgba(110,231,183,.28)" stroke-width="1">
            <ellipse cx="210" cy="160" rx="150" ry="118"></ellipse>
            <ellipse cx="210" cy="160" rx="96" ry="118"></ellipse>
            <ellipse cx="210" cy="160" rx="42" ry="118"></ellipse>
            <path d="M60 160 H360"></path>
            <path d="M78 104 H342"></path>
            <path d="M78 216 H342"></path>
            <path d="M108 62 H312"></path>
            <path d="M108 258 H312"></path>
          </g>
          <circle cx="248" cy="132" r="3.5" fill="#F6F1E6"></circle>
          <circle cx="176" cy="188" r="2.5" fill="#C6A15B"></circle>
        </svg>
      </div>
    </section>
    <section class="public-analyst" aria-label="Human analysts">
      <h2>A real human analyst</h2>
      <p>Every brief and every threat and risk assessment is researched, written and checked by experienced, qualified security risk analysts. They are SRMC-qualified, they work to ISO 31000 and ISO 31030, and they know the ground. Technology is used to speed the work. It does not replace the analyst.</p>
    </section>
    <section class="public-notes" aria-label="Platform notes">
      <article>
        <h2>Security briefs</h2>
        <p>Daily, weekly and monthly briefings are being prepared as part of the platform.</p>
      </article>
      <article>
        <h2>Threat and risk</h2>
        <p>Country threat and risk assessments will sit alongside the briefing cycle.</p>
      </article>
      <article>
        <h2>Journey support</h2>
        <p>Journey and crisis management support is being built to the same standard.</p>
      </article>
    </section>
    """


def coming_soon_page() -> Response:
    return render_public_page(
        title=COMING_SOON_TITLE,
        description=COMING_SOON_DESCRIPTION,
        body=coming_soon_body(),
        user=portal_auth.current_user(),
    )


def robots_txt() -> Response:
    body = (
        "User-agent: *\n"
        "Allow: /$\n"
        "Disallow: /\n"
        "Sitemap: https://emerald-georisk.com/sitemap.xml\n"
    )
    response = Response(body, mimetype="text/plain")
    response.headers["Cache-Control"] = "no-store"
    return response


def sitemap_xml() -> Response:
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url><loc>https://emerald-georisk.com/</loc></url>\n"
        "</urlset>\n"
    )
    response = Response(body, mimetype="application/xml")
    response.headers["Cache-Control"] = "no-store"
    return response


def install(app) -> None:
    @app.get("/sitemap.xml")
    def public_sitemap() -> Response:
        if not is_public_host():
            return Response("Not found.\n", status=404, mimetype="text/plain")
        return sitemap_xml()
