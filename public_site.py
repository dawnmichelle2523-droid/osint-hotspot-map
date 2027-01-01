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
PUBLIC_PATHS = {"/", "/sitemap.xml", "/public/geopolitical-headlines"}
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


def _bridge_markup(user: dict[str, Any] | None, css_class: str = "public-signin") -> str:
    if user:
        href = html.escape(signed_in_destination(user), quote=True)
        return f'<a class="{css_class}" href="{href}">Go to the Operations Room</a>'
    return f'<a class="{css_class}" href="/portal/login">Staff and client sign-in</a>'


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
  <script src="/static/coming-soon/public.js" defer></script>
</head>
<body class="public-site">
  <a class="public-skip" href="#public-main">Skip to content</a>
  <header class="public-header">
    <div class="public-header-inner">
      <div class="public-brand">
        <img class="public-logo" src="/static/coming-soon/brand/esg-logo-light.png" width="1707" height="460" alt="Emerald Solutions Group">
        <div class="public-powered">
          <span>Powered by</span>
          <img src="/static/emerald-georiskglobal-light-horizontal.png" width="1113" height="342" alt="Emerald GeoRiskGlobal">
        </div>
      </div>
      <button class="public-menu" id="public-menu" type="button" aria-expanded="false" aria-controls="public-nav">Menu</button>
      <nav class="public-nav" id="public-nav" aria-label="Public">
        <a href="#about">About</a>
        <a href="#services">Services</a>
        <a href="#geopolitical">Geopolitical</a>
        <a href="#contact">Contact</a>
        {_bridge_markup(user)}
      </nav>
    </div>
  </header>
  <main id="public-main">
    {body}
  </main>
  <footer class="public-footer">
    <div class="public-footer-inner">
      <div class="public-brand">
        <img class="public-logo-dark" src="/static/coming-soon/brand/esg-logo-dark.png" width="1707" height="460" alt="Emerald Solutions Group">
        <div class="public-powered">
          <span>Powered by</span>
          <img src="/static/emerald-georiskglobal-dark-horizontal.png" width="1113" height="342" alt="Emerald GeoRiskGlobal">
        </div>
      </div>
      <div>
        <p><a href="mailto:riskdesk@emerald-georisk.com">riskdesk@emerald-georisk.com</a></p>
        <p>{_bridge_markup(user, "public-bridge")}</p>
        <p>Coming soon - 2027</p>
      </div>
    </div>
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
      <div class="public-hero-inner">
        <div class="public-hero-copy">
          <p class="public-badge">Coming soon - 2027</p>
          <h1>Risk Intelligence</h1>
          <p class="public-strap">Risk intelligence with a real human analyst behind every brief</p>
          <p class="public-lead">Emerald GeoRiskGlobal is Emerald Solutions Group's own risk intelligence platform. The team has been working behind the scenes, and the platform is coming soon in 2027.</p>
          <p class="public-actions">
            <a class="public-button" href="mailto:riskdesk@emerald-georisk.com?subject=Emerald%20GeoRiskGlobal%20-%20Register%20interest">Register interest</a>
            <a class="public-button-secondary" href="/portal/login">Sign in</a>
          </p>
        </div>
        <div class="public-globe" aria-hidden="true">
          <svg viewBox="0 0 460 420" role="presentation">
            <defs>
              <radialGradient id="globeGlow" cx="50%" cy="45%" r="55%">
                <stop offset="0%" stop-color="#1d6b4a"></stop>
                <stop offset="70%" stop-color="#0b241c"></stop>
                <stop offset="100%" stop-color="#071A14"></stop>
              </radialGradient>
            </defs>
            <circle cx="230" cy="210" r="168" fill="url(#globeGlow)" stroke="rgba(61,220,151,.45)" stroke-width="1.5"></circle>
            <g fill="none" stroke="rgba(214,255,233,.28)" stroke-width="1">
              <ellipse cx="230" cy="210" rx="168" ry="62"></ellipse>
              <ellipse cx="230" cy="210" rx="168" ry="118"></ellipse>
              <ellipse cx="230" cy="210" rx="78" ry="168"></ellipse>
              <ellipse cx="230" cy="210" rx="128" ry="168"></ellipse>
              <path d="M62 210 H398"></path>
              <path d="M86 132 H374"></path>
              <path d="M86 288 H374"></path>
            </g>
            <circle cx="292" cy="168" r="4" fill="#F6F1E6"></circle>
            <circle cx="292" cy="168" r="4" fill="none" stroke="#3DDC97" class="pulse"></circle>
            <circle cx="176" cy="246" r="3.5" fill="#F6F1E6"></circle>
            <circle cx="176" cy="246" r="3.5" fill="none" stroke="#3DDC97" class="pulse delay"></circle>
            <circle cx="248" cy="268" r="3" fill="#C6A15B"></circle>
          </svg>
        </div>
      </div>
    </section>

    <section class="public-section reveal" id="about">
      <p class="public-kicker">About</p>
      <h2>Prepared behind the scenes</h2>
      <p class="public-copy">The team has been working behind the scenes on daily, weekly and monthly security briefs, country threat and risk assessments, and journey and crisis management support, aligned with ISO 31000 and ISO 31030. Emerald GeoRiskGlobal is coming soon in 2027.</p>
    </section>

    <section class="public-section reveal" id="services">
      <p class="public-kicker">Services</p>
      <h2>What the platform is being built to support</h2>
      <div class="public-cards">
        <article class="public-card">
          <svg viewBox="0 0 36 36" aria-hidden="true"><rect x="7" y="5" width="22" height="26" rx="2" fill="none" stroke="#0E5A36" stroke-width="1.6"></rect><path d="M12 13 H24 M12 18 H24 M12 23 H20" stroke="#0E5A36" stroke-width="1.6"></path></svg>
          <h3>Security briefs</h3>
          <p>Daily, weekly and monthly briefings are being prepared as part of the platform.</p>
        </article>
        <article class="public-card">
          <svg viewBox="0 0 36 36" aria-hidden="true"><path d="M18 4 L31 10 V18 C31 25 25 30 18 32 C11 30 5 25 5 18 V10 Z" fill="none" stroke="#0E5A36" stroke-width="1.6"></path></svg>
          <h3>Threat and risk assessments</h3>
          <p>Country threat and risk assessments will sit alongside the briefing cycle.</p>
        </article>
        <article class="public-card">
          <svg viewBox="0 0 36 36" aria-hidden="true"><circle cx="18" cy="18" r="12" fill="none" stroke="#0E5A36" stroke-width="1.6"></circle><path d="M18 10 V18 L24 22" fill="none" stroke="#0E5A36" stroke-width="1.6"></path></svg>
          <h3>Journey management</h3>
          <p>Journey support is being built to the same standard as the written assessments.</p>
        </article>
        <article class="public-card">
          <svg viewBox="0 0 36 36" aria-hidden="true"><path d="M18 6 L32 30 H4 Z" fill="none" stroke="#0E5A36" stroke-width="1.6"></path><path d="M18 15 V21" stroke="#0E5A36" stroke-width="1.6"></path><circle cx="18" cy="25" r="1.2" fill="#0E5A36"></circle></svg>
          <h3>Crisis management</h3>
          <p>Crisis management support is being prepared for the same operating picture.</p>
        </article>
      </div>
    </section>

    <section class="public-analyst reveal" aria-label="Human analysts">
      <div class="public-section">
        <p class="public-kicker">Analysts</p>
        <h2>A real human analyst</h2>
        <p>Every brief and every threat and risk assessment is researched, written and checked by experienced, qualified security risk analysts. They are SRMC-qualified, they work to ISO 31000 and ISO 31030, and they know the ground. Technology is used to speed the work. It does not replace the analyst.</p>
        <div class="public-standards">
          <span>SRMC-qualified analysts</span>
          <span>ISO 31000</span>
          <span>ISO 31030</span>
        </div>
      </div>
    </section>

    <section class="public-coverage reveal" aria-label="Coverage">
      <div class="public-section">
        <p class="public-kicker">Coverage</p>
        <h2>Regions in preparation</h2>
        <p class="public-copy">The desk is preparing coverage across these regions and countries. This page does not open the platform.</p>
        <div class="public-regions">
          <strong>Middle East</strong>
          <strong>Africa</strong>
          <strong>Europe and Ukraine</strong>
        </div>
        <div class="public-pills">
          <span>Syria</span><span>Iraq</span><span>Saudi Arabia</span><span>Lebanon</span><span>Sudan</span><span>Kenya</span><span>Uganda</span><span>Mali</span><span>Cuba</span>
        </div>
      </div>
    </section>

    <section class="public-section reveal" id="geopolitical">
      <p class="public-kicker">Geopolitical</p>
      <h2>Latest world headlines</h2>
      <p class="public-copy">A short public view of open-source geopolitical headlines. Each card shows the headline, source, UK time and link when a feed returns it.</p>
      <div class="public-geo-toolbar" role="group" aria-label="Headline region">
        <button class="is-active" type="button" data-geo-region="Global">Global</button>
        <button type="button" data-geo-region="Middle East">Middle East</button>
        <button type="button" data-geo-region="Africa">Africa</button>
        <button type="button" data-geo-region="Europe and Russia/Ukraine">Europe and Russia/Ukraine</button>
        <button type="button" data-geo-region="Asia-Pacific">Asia-Pacific</button>
        <button type="button" data-geo-region="Americas">Americas</button>
      </div>
      <div class="public-geo-grid" id="public-geo-grid"></div>
      <p class="public-empty" id="public-geo-empty" hidden>No headlines were returned for this filter.</p>
      <p class="public-note">Full Geopolitical News Reports are for signed-in staff and clients.</p>
    </section>

    <section class="public-contact reveal" id="contact">
      <div class="public-section">
        <p class="public-kicker">Contact</p>
        <h2>Register interest</h2>
        <p>Write to <a href="mailto:riskdesk@emerald-georisk.com">riskdesk@emerald-georisk.com</a>. The platform is coming soon in 2027.</p>
      </div>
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


def public_headline_payload(region: str = "") -> dict[str, Any]:
    import geopolitical_news

    payload = geopolitical_news.headline_payload(region, "")
    items = []
    for item in (payload.get("items") or [])[:6]:
        items.append(
            {
                "title": item.get("title") or "",
                "source_name": item.get("source_name") or "",
                "time_uk": item.get("time_uk") or "",
                "url": item.get("url") or "",
                "region": item.get("region") or "",
            }
        )
    return {"ok": True, "region": payload.get("region") or "Global", "items": items, "empty": not items}


def install(app) -> None:
    @app.get("/sitemap.xml")
    def public_sitemap() -> Response:
        if not is_public_host():
            return Response("Not found.\n", status=404, mimetype="text/plain")
        return sitemap_xml()

    @app.get("/public/geopolitical-headlines")
    def public_geopolitical_headlines() -> Response:
        if not is_public_host():
            return Response("Not found.\n", status=404, mimetype="text/plain")
        from flask import jsonify

        response = jsonify(public_headline_payload(request.args.get("region") or ""))
        response.headers["Cache-Control"] = "no-store"
        return response
