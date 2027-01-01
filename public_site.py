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
  <link rel="preload" href="/static/portal/fonts/inter-latin-600.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="/static/portal/fonts/playfair-display-latin-600.woff2" as="font" type="font/woff2" crossorigin>
  <meta name="theme-color" content="#071A14">
  <link rel="stylesheet" href="/static/coming-soon/public.css?v=5">
  <script src="/static/coming-soon/public.js?v=5" defer></script>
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
        <a href="#platform">Platform</a>
        <a href="#services">Services</a>
        <a href="#flash-reports">Flash reports</a>
        <a href="#geopolitical">Geopolitical</a>
        <a href="#coverage">Coverage</a>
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
        <div class="public-map-hero" aria-hidden="true">
          <img class="map-land" src="/static/coming-soon/world-map.svg" width="1000" height="500" alt="">
          <span class="map-pulse" style="left:52%;top:38%"></span>
          <span class="map-pulse delay" style="left:58%;top:46%"></span>
          <span class="map-pulse" style="left:47%;top:52%"></span>
        </div>
      </div>
    </section>

    <section class="public-section reveal" id="about">
      <p class="public-kicker">About</p>
      <h2>Prepared behind the scenes</h2>
      <p class="public-copy">The team has been working behind the scenes on daily, weekly and monthly security briefs, country threat and risk assessments, and journey and crisis management support, aligned with ISO 31000 and ISO 31030. Emerald GeoRiskGlobal is coming soon in 2027.</p>
    </section>

    <section class="public-section reveal" id="platform">
      <p class="public-kicker">Platform preview</p>
      <h2>A first look at the platform</h2>
      <p class="public-copy">The screens below show the look of the platform the team is building, including the health-app style risk graph used on country tiles. The figures are sample content for this preview.</p>
      <div class="preview-stage">
        <figure class="device device-laptop">
          <div class="device-laptop-screen">
            <div class="preview-app">
              <div class="preview-top"><span>Live picture</span><span>Sample view</span></div>
              <div class="preview-metrics">
                <article><span class="preview-ring" aria-hidden="true"></span><strong>12</strong><span>Incidents - 24h</span></article>
                <article><span class="preview-spark" aria-hidden="true"></span><strong>HIGH</strong><span>Threat level</span></article>
                <article><span class="preview-ring thin" aria-hidden="true"></span><strong>2</strong><span>Flash alerts</span></article>
                <article><span class="preview-spark alt" aria-hidden="true"></span><strong>18</strong><span>Journeys tracked</span></article>
              </div>
              <div class="preview-map">
                <img src="/static/coming-soon/coverage-map.svg" width="1000" height="560" alt="">
                <i class="preview-pin" style="left:46%;top:28%"></i>
                <i class="preview-pin delay" style="left:52%;top:36%"></i>
                <i class="preview-pin" style="left:58%;top:72%"></i>
              </div>
              <div class="preview-tiles">
                <article><b>Damascus</b><span class="preview-graph high" aria-hidden="true"><i></i><i></i><i></i><i></i></span><em>HIGH</em></article>
                <article><b>Baghdad</b><span class="preview-graph medium" aria-hidden="true"><i></i><i></i><i></i><i></i></span><em>MEDIUM</em></article>
                <article><b>Nairobi</b><span class="preview-graph low" aria-hidden="true"><i></i><i></i><i></i><i></i></span><em>LOW</em></article>
                <article><b>Riyadh</b><span class="preview-graph extreme" aria-hidden="true"><i></i><i></i><i></i><i></i></span><em>EXTREME</em></article>
              </div>
            </div>
          </div>
          <div class="device-laptop-base" aria-hidden="true"></div>
        </figure>
        <figure class="device device-phone">
          <div class="device-phone-screen">
            <div class="preview-app phone-app">
              <div class="preview-top"><span>Syria</span><span>Sample view</span></div>
              <article class="phone-hero-card">
                <span>Threat level</span>
                <strong>MEDIUM</strong>
                <span class="preview-graph medium large" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
              </article>
              <div class="preview-metrics phone-metrics">
                <article><strong>4</strong><span>Incidents - 24h</span></article>
                <article><strong>1</strong><span>Flash alerts</span></article>
              </div>
              <div class="preview-tiles phone-tiles">
                <article><b>Aleppo</b><span class="preview-graph high" aria-hidden="true"><i></i><i></i><i></i><i></i></span><em>HIGH</em></article>
                <article><b>Homs</b><span class="preview-graph low" aria-hidden="true"><i></i><i></i><i></i><i></i></span><em>LOW</em></article>
                <article><b>Deir ez-Zor</b><span class="preview-graph medium" aria-hidden="true"><i></i><i></i><i></i><i></i></span><em>MEDIUM</em></article>
                <article><b>Latakia</b><span class="preview-graph low" aria-hidden="true"><i></i><i></i><i></i><i></i></span><em>LOW</em></article>
              </div>
            </div>
          </div>
        </figure>
      </div>
      <p class="preview-caption">Illustrative preview</p>
    </section>

    <section class="public-section reveal" id="services">
      <p class="public-kicker">Services</p>
      <h2>The product set being prepared</h2>
      <p class="public-copy">The desk is preparing regular briefs, local assessments and operational support for the areas it covers. Emerald GeoRiskGlobal is coming soon in 2027.</p>
      <div class="public-cards public-cards-wide">
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4h12v16H6zM9 8h6M9 12h6M9 16h4"/></svg><h3>Daily, Weekly and Monthly Briefs</h3><p>Regular security briefs for the areas the desk covers.</p></article>
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5" width="16" height="15" rx="2"/><path d="M8 3v4M16 3v4M4 10h16"/></svg><h3>The Week Ahead</h3><p>A seven-day outlook for movement planning.</p></article>
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l8 4v6c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V7z"/></svg><h3>Country Threat and Risk Assessments</h3><p>Issued weekly, with every rating change explained.</p></article>
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16v12H4zM4 12h16M12 6v12"/></svg><h3>Regional and local reports</h3><p>Regional reports and governorate or province-level reports.</p></article>
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c2.5 2.8 2.5 13.2 0 16M12 4c-2.5 2.8-2.5 13.2 0 16"/></svg><h3>Live security incident map</h3><p>A live map of security incidents, drawn for the areas the desk covers.</p></article>
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h10M4 17h13"/></svg><h3>Country news tickers</h3><p>Country headline tickers drawn from open sources.</p></article>
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 8v5l3 2"/></svg><h3>Journey management</h3><p>Journey support built to the same standard as the written assessments.</p></article>
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4l9 16H3z"/><path d="M12 10v4M12 16.5v.5"/></svg><h3>Crisis management</h3><p>Crisis management support for a serious incident.</p></article>
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s7-5.2 7-11a7 7 0 1 0-14 0c0 5.8 7 11 7 11z"/><circle cx="12" cy="10" r="2.2"/></svg><h3>Travel risk management</h3><p>Travel risk management aligned with ISO 31030.</p></article>
        <article class="public-card"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 16c4-6 10-6 14 0M8 13c2.4-3 5.6-3 8 0"/><circle cx="12" cy="18" r="1.2"/></svg><h3>Starlink and connectivity awareness</h3><p>Awareness of Starlink and wider connectivity conditions.</p></article>
      </div>
      <div class="public-legend" aria-label="Risk colour legend">
        <p>Risk colours</p>
        <span><i style="background:#00B050"></i>LOW</span>
        <span><i style="background:#FFC000"></i>MEDIUM</span>
        <span><i style="background:#FF0000"></i>HIGH</span>
        <span><i style="background:#000000"></i>EXTREME</span>
      </div>
    </section>

    <section class="public-section reveal" id="flash-reports">
      <p class="public-kicker">Flash reports</p>
      <h2>Rapid alerts when a serious incident meets a set trigger</h2>
      <p class="public-copy">Flash Reports are rapid alerts issued within hours when a serious incident meets set triggers. Each alert is verified by an official statement or two independent sources, and reviewed by an analyst before issue.</p>
      <ul class="public-triggers">
        <li>Mass-casualty or explosive attacks</li>
        <li>Airport, airspace or border closures</li>
        <li>Curfews and lockdowns</li>
        <li>Attacks on energy sites</li>
        <li>Attacks on foreign nationals or aid workers</li>
        <li>Maritime attacks</li>
      </ul>
    </section>

    <section class="public-section reveal" id="how-it-works">
      <p class="public-kicker">How it works</p>
      <h2>Collected, checked, then issued</h2>
      <ol class="public-steps">
        <li><strong>Open sources</strong><span>Open sources are collected and geolocated by the desk.</span></li>
        <li><strong>Analyst review</strong><span>A qualified analyst writes and checks the assessment.</span></li>
        <li><strong>Issue</strong><span>The finished brief is prepared for issue. The platform is coming soon in 2027.</span></li>
      </ol>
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

    <section class="public-coverage reveal" id="coverage" aria-label="Coverage">
      <div class="public-section">
        <p class="public-kicker">Coverage</p>
        <h2>Areas the desk is preparing</h2>
        <p class="public-copy">The desk is preparing coverage for these countries and the wider Middle East. The map shows where that work is focused.</p>
        <div class="public-map" aria-hidden="true">
          <img src="/static/coming-soon/coverage-map.svg" width="1000" height="560" alt="">
        </div>
        <div class="public-coverage-grid">
          <article>
            <h3>Syria</h3>
            <p>All 14 governorates</p>
            <div class="public-pills"><span>Damascus</span><span>Rif Dimashq</span><span>Aleppo</span><span>Idlib</span><span>Latakia</span><span>Tartus</span><span>Hama</span><span>Homs</span><span>Raqqa</span><span>Deir ez-Zor</span><span>Al-Hasakah</span><span>Daraa</span><span>Quneitra</span><span>As-Suwayda</span></div>
          </article>
          <article>
            <h3>Iraq</h3>
            <p>All governorates and the Kurdistan Region</p>
            <div class="public-pills"><span>Baghdad</span><span>Basra</span><span>Nineveh</span><span>Erbil</span><span>Sulaymaniyah</span><span>Duhok</span><span>Halabja</span><span>Kirkuk</span><span>Anbar</span><span>Diyala</span><span>Salah ad-Din</span><span>Babil</span><span>Karbala</span><span>Najaf</span><span>Wasit</span><span>Qadisiyyah</span><span>Maysan</span><span>Dhi Qar</span><span>Muthanna</span></div>
          </article>
          <article>
            <h3>Saudi Arabia</h3>
            <p>Country coverage in preparation</p>
          </article>
          <article>
            <h3>Wider Middle East</h3>
            <p>Including Strait of Hormuz and Arabian Gulf maritime posture</p>
          </article>
          <article>
            <h3>Sudan and Kenya</h3>
            <p>More African countries coming</p>
          </article>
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
