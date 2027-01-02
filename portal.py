"""Multi-tenant client intelligence portal routes.

Hostname emerald-georisk.com serves the Emerald portal at /. Path aliases
/portal/emerald and /emerald keep the same library available on georiskglobal.com.
The existing OSINT map routes are unchanged.
"""

from __future__ import annotations

import html
import json
import os
import time
from pathlib import Path
from urllib.parse import quote

from flask import (
    Blueprint,
    Response,
    abort,
    jsonify,
    redirect,
    request,
    send_file,
    send_from_directory,
    session,
    stream_with_context,
)

import portal_auth
import portal_config
import portal_library as document_library
import portal_mcp
import portal_ops
import portal_clients
import portal_global
import portal_ops_home
import portal_ops_room
import portal_ratings
import portal_proposals
import portal_records
import portal_reset
import portal_service
import portal_store
import portal_iraq
import portal_sudan
import portal_kenya
import portal_ksa
import portal_middle_east
import portal_syria
import portal_viewers

ROOT = Path(__file__).resolve().parent
PAGES = ROOT / "static" / "portal"
portal_bp = Blueprint("portal", __name__)


SYRIA_LOGO = "/static/portal/brand/syria/emerald-solutions-syria-logo.png"
SYRIA_LOGO_DARK = "/static/portal/brand/syria/emerald-solutions-syria-logo-dark.png"
GEORISK_LOGO = "/static/portal/brand/emerald-georiskglobal-light.webp"
GEORISK_LOGO_IVORY = "/static/emerald-georiskglobal-light-horizontal.png"
GEORISK_LOGO_DARK = "/static/emerald-georiskglobal-dark-horizontal.png"
SYRIA_POWERED_BY = (
    '<div class="syria-powered-by" role="contentinfo">'
    "<span>Powered by</span>"
    f'<img class="powered-by-ivory" src="{GEORISK_LOGO_IVORY}" width="220" height="68" alt="Emerald GeoRiskGlobal">'
    f'<img class="powered-by-dark" src="{GEORISK_LOGO_DARK}" width="220" height="68" alt="">'
    "</div>"
)
ME_LOGO = "/static/portal/brand/middle-east/esg-logo-light.png"
ME_LOGO_DARK = "/static/portal/brand/middle-east/esg-logo-dark.png"
ME_POWERED_BY = (
    '<div class="middle-east-powered-by" role="contentinfo">'
    "<span>Powered by</span>"
    f'<img class="powered-by-ivory" src="{GEORISK_LOGO_IVORY}" width="220" height="68" alt="Emerald GeoRiskGlobal">'
    f'<img class="powered-by-dark" src="{GEORISK_LOGO_DARK}" width="220" height="68" alt="">'
    "</div>"
)
KSA_POWERED_BY = (
    '<div class="ksa-powered-by" role="contentinfo">'
    "<span>Powered by</span>"
    f'<img class="powered-by-ivory" src="{GEORISK_LOGO_IVORY}" width="220" height="68" alt="Emerald GeoRiskGlobal">'
    f'<img class="powered-by-dark" src="{GEORISK_LOGO_DARK}" width="220" height="68" alt="">'
    "</div>"
)
IRAQ_POWERED_BY = (
    '<div class="iraq-powered-by" role="contentinfo">'
    "<span>Powered by</span>"
    f'<img class="powered-by-ivory" src="{GEORISK_LOGO_IVORY}" width="220" height="68" alt="Emerald GeoRiskGlobal">'
    f'<img class="powered-by-dark" src="{GEORISK_LOGO_DARK}" width="220" height="68" alt="">'
    "</div>"
)
SUDAN_POWERED_BY = (
    '<div class="sudan-powered-by" role="contentinfo">'
    "<span>Powered by</span>"
    f'<img class="powered-by-ivory" src="{GEORISK_LOGO_IVORY}" width="220" height="68" alt="Emerald GeoRiskGlobal">'
    f'<img class="powered-by-dark" src="{GEORISK_LOGO_DARK}" width="220" height="68" alt="">'
    "</div>"
)
KENYA_POWERED_BY = (
    '<div class="kenya-powered-by" role="contentinfo">'
    "<span>Powered by</span>"
    f'<img class="powered-by-ivory" src="{GEORISK_LOGO_IVORY}" width="220" height="68" alt="Emerald GeoRiskGlobal">'
    f'<img class="powered-by-dark" src="{GEORISK_LOGO_DARK}" width="220" height="68" alt="">'
    "</div>"
)
OPS_HEADER_LOGOS = (
    f'<img class="logo logo-desktop" src="{GEORISK_LOGO}" width="360" height="111" alt="Emerald GeoRiskGlobal">'
    f'<img class="logo-mark" src="{GEORISK_LOGO}" width="360" height="111" alt="">'
)
OPS_VIEWER_LOGO = f'<img class="logo" src="{GEORISK_LOGO}" width="360" height="111" alt="Emerald GeoRiskGlobal">'


def _header_powered_by(kind: str) -> str:
    css = {
        "syria": "syria-header-powered-by",
        "middle-east": "middle-east-header-powered-by",
        "ksa": "ksa-header-powered-by",
        "iraq": "iraq-header-powered-by",
        "sudan": "sudan-header-powered-by",
        "kenya": "kenya-header-powered-by",
    }.get(kind, "middle-east-header-powered-by")
    return (
        f'<div class="{css}" role="note">'
        "<span>Powered by</span>"
        f'<img class="powered-by-ivory" src="{GEORISK_LOGO_IVORY}" width="220" height="68" alt="Emerald GeoRiskGlobal">'
        f'<img class="powered-by-dark" src="{GEORISK_LOGO_DARK}" width="220" height="68" alt="">'
        "</div>"
    )


def _site_logo_pair(light: str, dark: str, alt: str, css_class: str, width: int, height: int) -> str:
    return (
        f'<img class="{css_class} logo-on-light" src="{light}" width="{width}" height="{height}" alt="{html.escape(alt, quote=True)}">'
        f'<img class="{css_class} logo-on-dark" src="{dark}" width="{width}" height="{height}" alt="">'
    )


def _header_brand_lockup(kind: str, *, viewer: bool = False) -> str:
    if kind == "syria":
        light, dark, alt, width, height = SYRIA_LOGO, SYRIA_LOGO_DARK, "Emerald Solutions Syria", 322, 306
    else:
        light, dark, alt, width, height = ME_LOGO, ME_LOGO_DARK, "Emerald Solutions Group", 1707, 460
    if viewer:
        logos = _site_logo_pair(light, dark, alt, "logo", width, height)
    else:
        logos = (
            _site_logo_pair(light, dark, alt, "logo logo-desktop", width, height)
            + _site_logo_pair(light, dark, alt, "logo-mark", width, height)
        )
    return f'<div class="site-brand-lockup">{logos}{_header_powered_by(kind)}</div>'


def _apply_standalone_header(markup: str, kind: str) -> str:
    lockup = _header_brand_lockup(kind, viewer=False)
    viewer_lockup = _header_brand_lockup(kind, viewer=True)
    desktop = f'<img class="logo logo-desktop" src="{GEORISK_LOGO}" width="360" height="111" alt="Emerald GeoRiskGlobal">'
    mark = f'<img class="logo-mark" src="{GEORISK_LOGO}" width="360" height="111" alt="">'
    if desktop in markup and mark in markup:
        markup = markup.replace(desktop, "", 1)
        markup = markup.replace(mark, lockup, 1)
    elif OPS_VIEWER_LOGO in markup:
        markup = markup.replace(OPS_VIEWER_LOGO, viewer_lockup, 1)
    return markup


def _syria_brand_markup(markup: str, *, signin: bool = False) -> str:
    markup = markup.replace('href="/static/favicon.ico?v=6"', 'href="/static/portal/brand/syria/favicon.ico?v=1"')
    markup = markup.replace(
        'href="/static/favicon-32x32.png?v=6"',
        'href="/static/portal/brand/syria/favicon-32x32.png?v=1"',
    )
    markup = markup.replace(
        'href="/static/apple-touch-icon.png?v=6"',
        'href="/static/portal/brand/syria/apple-touch-icon.png?v=1"',
    )
    if signin:
        markup = markup.replace(GEORISK_LOGO, SYRIA_LOGO)
        markup = markup.replace(
            f'src="{SYRIA_LOGO}" width="360" height="111" alt="Emerald GeoRiskGlobal"',
            f'src="{SYRIA_LOGO}" width="322" height="306" alt="Emerald Solutions Syria"',
        )
        markup = markup.replace('width="360" height="111"', 'width="322" height="306"')
    else:
        markup = _apply_standalone_header(markup, "syria")
    if "<title>" in markup:
        start = markup.index("<title>")
        end = markup.index("</title>", start)
        title = "Sign in - Emerald Solutions Syria" if signin else "Syria - Emerald Solutions Syria"
        markup = markup[:start] + "<title>" + title + "</title>" + markup[end + len("</title>") :]
    if 'href="/static/portal/ivory.css"' in markup and "syria-site.css" not in markup:
        markup = markup.replace(
            'href="/static/portal/ivory.css"',
            'href="/static/portal/ivory.css">\n  <link rel="stylesheet" href="/static/portal/syria-site.css"',
            1,
        )
    if signin:
        markup = markup.replace("<body>", '<body class="syria-signin">', 1)
        markup = markup.replace("CLIENT INTELLIGENCE PORTAL", "EMERALD SOLUTIONS SYRIA")
        markup = markup.replace(
            "Published regional briefs and risk assessments for authorised Emerald Solutions recipients.",
            "Sign in to open the Syria live picture, briefs and risk assessments.",
        )
        markup = markup.replace("Enter portal", "Enter Syria site")
        needle = f'<img class="light-logo" src="{SYRIA_LOGO}" width="322" height="306" alt="Emerald Solutions Syria">'
        if needle in markup and "syria-powered-by" not in markup:
            markup = markup.replace(needle, needle + SYRIA_POWERED_BY, 1)
    elif "syria-powered-by" not in markup:
        markup = markup.replace("</body>", SYRIA_POWERED_BY + "\n</body>", 1)
    return markup


def _ksa_brand_markup(markup: str, *, signin: bool = False) -> str:
    markup = markup.replace('href="/static/favicon.ico?v=6"', 'href="/static/portal/brand/middle-east/favicon.ico?v=1"')
    markup = markup.replace(
        'href="/static/favicon-32x32.png?v=6"',
        'href="/static/portal/brand/middle-east/favicon-32x32.png?v=1"',
    )
    markup = markup.replace(
        'href="/static/apple-touch-icon.png?v=6"',
        'href="/static/portal/brand/middle-east/apple-touch-icon.png?v=1"',
    )
    if signin:
        markup = markup.replace(GEORISK_LOGO, ME_LOGO)
        markup = markup.replace(
            f'src="{ME_LOGO}" width="360" height="111" alt="Emerald GeoRiskGlobal"',
            f'src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group"',
        )
    else:
        markup = _apply_standalone_header(markup, "ksa")
    if "<title>" in markup:
        start = markup.index("<title>")
        end = markup.index("</title>", start)
        title = "Sign in - Emerald Solutions Group" if signin else "Saudi Arabia - Emerald Solutions Group"
        markup = markup[:start] + "<title>" + title + "</title>" + markup[end + len("</title>") :]
    if 'href="/static/portal/ivory.css"' in markup and "ksa-site.css" not in markup:
        markup = markup.replace(
            'href="/static/portal/ivory.css"',
            'href="/static/portal/ivory.css">\n  <link rel="stylesheet" href="/static/portal/ksa-site.css"',
            1,
        )
    if "saudi-regions.js" not in markup:
        markup = markup.replace(
            '<script src="/static/portal/syria-governorates.js"></script>',
            '<script src="/static/portal/syria-governorates.js"></script>\n  <script src="/static/portal/saudi-regions.js"></script>',
            1,
        )
    if signin:
        markup = markup.replace("<body>", '<body class="ksa-signin">', 1)
        markup = markup.replace("CLIENT INTELLIGENCE PORTAL", "EMERALD SOLUTIONS GROUP")
        markup = markup.replace(
            "Published regional briefs and risk assessments for authorised Emerald Solutions recipients.",
            "Sign in to open the Saudi Arabia live picture, briefs and risk assessments.",
        )
        markup = markup.replace("Enter portal", "Enter Saudi Arabia site")
        needle = f'<img class="light-logo" src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group">'
        if needle in markup and "ksa-powered-by" not in markup:
            markup = markup.replace(needle, needle + KSA_POWERED_BY, 1)
    elif "ksa-powered-by" not in markup:
        markup = markup.replace("</body>", KSA_POWERED_BY + "\n</body>", 1)
    return markup


def _iraq_brand_markup(markup: str, *, signin: bool = False) -> str:
    markup = markup.replace('href="/static/favicon.ico?v=6"', 'href="/static/portal/brand/middle-east/favicon.ico?v=1"')
    markup = markup.replace(
        'href="/static/favicon-32x32.png?v=6"',
        'href="/static/portal/brand/middle-east/favicon-32x32.png?v=1"',
    )
    markup = markup.replace(
        'href="/static/apple-touch-icon.png?v=6"',
        'href="/static/portal/brand/middle-east/apple-touch-icon.png?v=1"',
    )
    if signin:
        markup = markup.replace(GEORISK_LOGO, ME_LOGO)
        markup = markup.replace(
            f'src="{ME_LOGO}" width="360" height="111" alt="Emerald GeoRiskGlobal"',
            f'src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group"',
        )
    else:
        markup = _apply_standalone_header(markup, "iraq")
    if "<title>" in markup:
        start = markup.index("<title>")
        end = markup.index("</title>", start)
        title = "Sign in - Emerald Solutions Group" if signin else "Iraq - Emerald Solutions Group"
        markup = markup[:start] + "<title>" + title + "</title>" + markup[end + len("</title>") :]
    if 'href="/static/portal/ivory.css"' in markup and "iraq-site.css" not in markup:
        markup = markup.replace(
            'href="/static/portal/ivory.css"',
            'href="/static/portal/ivory.css">\n  <link rel="stylesheet" href="/static/portal/iraq-site.css"',
            1,
        )
    if "iraq-governorates.js" not in markup:
        markup = markup.replace(
            '<script src="/static/portal/syria-governorates.js"></script>',
            '<script src="/static/portal/syria-governorates.js"></script>\n  <script src="/static/portal/iraq-governorates.js"></script>',
            1,
        )
    if signin:
        markup = markup.replace("<body>", '<body class="iraq-signin">', 1)
        markup = markup.replace("CLIENT INTELLIGENCE PORTAL", "EMERALD SOLUTIONS GROUP")
        markup = markup.replace(
            "Published regional briefs and risk assessments for authorised Emerald Solutions recipients.",
            "Sign in to open the Iraq live picture, briefs and risk assessments.",
        )
        markup = markup.replace("Enter portal", "Enter Iraq site")
        needle = f'<img class="light-logo" src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group">'
        if needle in markup and "iraq-powered-by" not in markup:
            markup = markup.replace(needle, needle + IRAQ_POWERED_BY, 1)
    elif "iraq-powered-by" not in markup:
        markup = markup.replace("</body>", IRAQ_POWERED_BY + "\n</body>", 1)
    return markup


def _sudan_brand_markup(markup: str, *, signin: bool = False) -> str:
    markup = markup.replace('href="/static/favicon.ico?v=6"', 'href="/static/portal/brand/middle-east/favicon.ico?v=1"')
    markup = markup.replace(
        'href="/static/favicon-32x32.png?v=6"',
        'href="/static/portal/brand/middle-east/favicon-32x32.png?v=1"',
    )
    markup = markup.replace(
        'href="/static/apple-touch-icon.png?v=6"',
        'href="/static/portal/brand/middle-east/apple-touch-icon.png?v=1"',
    )
    if signin:
        markup = markup.replace(GEORISK_LOGO, ME_LOGO)
        markup = markup.replace(
            f'src="{ME_LOGO}" width="360" height="111" alt="Emerald GeoRiskGlobal"',
            f'src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group"',
        )
    else:
        markup = _apply_standalone_header(markup, "sudan")
    if "<title>" in markup:
        start = markup.index("<title>")
        end = markup.index("</title>", start)
        title = "Sign in - Emerald Solutions Group" if signin else "Sudan - Emerald Solutions Group"
        markup = markup[:start] + "<title>" + title + "</title>" + markup[end + len("</title>") :]
    if 'href="/static/portal/ivory.css"' in markup and "sudan-site.css" not in markup:
        markup = markup.replace(
            'href="/static/portal/ivory.css"',
            'href="/static/portal/ivory.css">\n  <link rel="stylesheet" href="/static/portal/sudan-site.css"',
            1,
        )
    if "sudan-states.js" not in markup:
        markup = markup.replace(
            '<script src="/static/portal/syria-governorates.js"></script>',
            '<script src="/static/portal/syria-governorates.js"></script>\n  <script src="/static/portal/sudan-states.js"></script>',
            1,
        )
    if signin:
        markup = markup.replace("<body>", '<body class="sudan-signin">', 1)
        markup = markup.replace("CLIENT INTELLIGENCE PORTAL", "EMERALD SOLUTIONS GROUP")
        markup = markup.replace(
            "Published regional briefs and risk assessments for authorised Emerald Solutions recipients.",
            "Sign in to open the Sudan live picture, briefs and risk assessments.",
        )
        markup = markup.replace("Enter portal", "Enter Sudan site")
        needle = f'<img class="light-logo" src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group">'
        if needle in markup and "sudan-powered-by" not in markup:
            markup = markup.replace(needle, needle + SUDAN_POWERED_BY, 1)
    elif "sudan-powered-by" not in markup:
        markup = markup.replace("</body>", SUDAN_POWERED_BY + "\n</body>", 1)
    return markup


def _kenya_brand_markup(markup: str, *, signin: bool = False) -> str:
    markup = markup.replace('href="/static/favicon.ico?v=6"', 'href="/static/portal/brand/middle-east/favicon.ico?v=1"')
    markup = markup.replace(
        'href="/static/favicon-32x32.png?v=6"',
        'href="/static/portal/brand/middle-east/favicon-32x32.png?v=1"',
    )
    markup = markup.replace(
        'href="/static/apple-touch-icon.png?v=6"',
        'href="/static/portal/brand/middle-east/apple-touch-icon.png?v=1"',
    )
    if signin:
        markup = markup.replace(GEORISK_LOGO, ME_LOGO)
        markup = markup.replace(
            f'src="{ME_LOGO}" width="360" height="111" alt="Emerald GeoRiskGlobal"',
            f'src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group"',
        )
    else:
        markup = _apply_standalone_header(markup, "kenya")
    if "<title>" in markup:
        start = markup.index("<title>")
        end = markup.index("</title>", start)
        title = "Sign in - Emerald Solutions Group" if signin else "Kenya - Emerald Solutions Group"
        markup = markup[:start] + "<title>" + title + "</title>" + markup[end + len("</title>") :]
    if 'href="/static/portal/ivory.css"' in markup and "kenya-site.css" not in markup:
        markup = markup.replace(
            'href="/static/portal/ivory.css"',
            'href="/static/portal/ivory.css">\n  <link rel="stylesheet" href="/static/portal/kenya-site.css"',
            1,
        )
    if "kenya-counties.js" not in markup:
        markup = markup.replace(
            '<script src="/static/portal/syria-governorates.js"></script>',
            '<script src="/static/portal/syria-governorates.js"></script>\n  <script src="/static/portal/kenya-counties.js"></script>',
            1,
        )
    if signin:
        markup = markup.replace("<body>", '<body class="kenya-signin">', 1)
        markup = markup.replace("CLIENT INTELLIGENCE PORTAL", "EMERALD SOLUTIONS GROUP")
        markup = markup.replace(
            "Published regional briefs and risk assessments for authorised Emerald Solutions recipients.",
            "Sign in to open the Kenya live picture, briefs and risk assessments.",
        )
        markup = markup.replace("Enter portal", "Enter Kenya site")
        needle = f'<img class="light-logo" src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group">'
        if needle in markup and "kenya-powered-by" not in markup:
            markup = markup.replace(needle, needle + KENYA_POWERED_BY, 1)
    elif "kenya-powered-by" not in markup:
        markup = markup.replace("</body>", KENYA_POWERED_BY + "\n</body>", 1)
    return markup


def _middle_east_brand_markup(markup: str, *, signin: bool = False) -> str:
    markup = markup.replace('href="/static/favicon.ico?v=6"', 'href="/static/portal/brand/middle-east/favicon.ico?v=1"')
    markup = markup.replace(
        'href="/static/favicon-32x32.png?v=6"',
        'href="/static/portal/brand/middle-east/favicon-32x32.png?v=1"',
    )
    markup = markup.replace(
        'href="/static/apple-touch-icon.png?v=6"',
        'href="/static/portal/brand/middle-east/apple-touch-icon.png?v=1"',
    )
    if signin:
        markup = markup.replace(GEORISK_LOGO, ME_LOGO)
        markup = markup.replace(
            f'src="{ME_LOGO}" width="360" height="111" alt="Emerald GeoRiskGlobal"',
            f'src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group"',
        )
    else:
        markup = _apply_standalone_header(markup, "middle-east")
    if "<title>" in markup:
        start = markup.index("<title>")
        end = markup.index("</title>", start)
        title = "Sign in - Emerald Solutions Group" if signin else "Middle East - Emerald Solutions Group"
        markup = markup[:start] + "<title>" + title + "</title>" + markup[end + len("</title>") :]
    if 'href="/static/portal/ivory.css"' in markup and "middle-east-site.css" not in markup:
        markup = markup.replace(
            'href="/static/portal/ivory.css"',
            'href="/static/portal/ivory.css">\n  <link rel="stylesheet" href="/static/portal/middle-east-site.css"',
            1,
        )
    if signin:
        markup = markup.replace("<body>", '<body class="middle-east-signin">', 1)
        markup = markup.replace("CLIENT INTELLIGENCE PORTAL", "EMERALD SOLUTIONS GROUP")
        markup = markup.replace(
            "Published regional briefs and risk assessments for authorised Emerald Solutions recipients.",
            "Sign in to open the Middle East live picture, briefs and risk assessments.",
        )
        markup = markup.replace("Enter portal", "Enter Middle East site")
        needle = f'<img class="light-logo" src="{ME_LOGO}" width="1707" height="460" alt="Emerald Solutions Group">'
        if needle in markup and "middle-east-powered-by" not in markup:
            markup = markup.replace(needle, needle + ME_POWERED_BY, 1)
    elif "middle-east-powered-by" not in markup:
        markup = markup.replace("</body>", ME_POWERED_BY + "\n</body>", 1)
    return markup


def _html(
    name: str,
    *,
    syria_site: bool = False,
    syria_signin: bool = False,
    middle_east_site: bool = False,
    middle_east_signin: bool = False,
    ksa_site: bool = False,
    ksa_signin: bool = False,
    iraq_site: bool = False,
    iraq_signin: bool = False,
    sudan_site: bool = False,
    sudan_signin: bool = False,
    kenya_site: bool = False,
    kenya_signin: bool = False,
) -> Response:
    path = PAGES / name
    if not path.is_file():
        abort(404)
    markup = path.read_text(encoding="utf-8")
    if syria_site or syria_signin:
        markup = _syria_brand_markup(markup, signin=syria_signin)
    if middle_east_site or middle_east_signin:
        markup = _middle_east_brand_markup(markup, signin=middle_east_signin)
    if ksa_site or ksa_signin:
        markup = _ksa_brand_markup(markup, signin=ksa_signin)
    if iraq_site or iraq_signin:
        markup = _iraq_brand_markup(markup, signin=iraq_signin)
    if sudan_site or sudan_signin:
        markup = _sudan_brand_markup(markup, signin=sudan_signin)
    if kenya_site or kenya_signin:
        markup = _kenya_brand_markup(markup, signin=kenya_signin)
    if syria_site and name == "operations.html":
        markup = markup.replace('<body class="ops-room">', '<body class="ops-room syria-site" data-site="syria">', 1)
        markup = markup.replace("Skip to operations room", "Skip to Syria picture")
    if middle_east_site and name == "operations.html":
        markup = markup.replace('<body class="ops-room">', '<body class="ops-room middle-east-site" data-site="middle-east">', 1)
        markup = markup.replace("Skip to operations room", "Skip to Middle East picture")
        markup = markup.replace(">Countries</button>", ">Middle East</button>", 1)
        markup = markup.replace(
            '<button class="chip" type="button" data-country-report="risk assessment">Country Threat and Risk Assessment</button>',
            "",
            1,
        )
    if ksa_site and name == "operations.html":
        markup = markup.replace('<body class="ops-room">', '<body class="ops-room ksa-site" data-site="ksa">', 1)
        markup = markup.replace("Skip to operations room", "Skip to Saudi Arabia picture")
        markup = markup.replace(">Countries</button>", ">Saudi Arabia</button>", 1)
        markup = markup.replace(">Daily briefs</button>", ">Saudi Arabia Daily Brief</button>", 1)
        markup = markup.replace(">Flash Reports</button>", ">Saudi Arabia Flash Reports</button>", 1)
        markup = markup.replace(">Weekly briefs</button>", ">Saudi Arabia Weekly Brief</button>", 1)
        markup = markup.replace(">Monthly briefs</button>", ">Saudi Arabia Monthly Brief</button>", 1)
        markup = markup.replace(
            ">Country Threat and Risk Assessment</button>",
            ">Saudi Arabia Country Threat and Risk Assessment</button>",
            1,
        )
        markup = markup.replace(">Governorates</h2>", ">Regions</h2>", 1)
        markup = markup.replace('aria-label="Governorates"', 'aria-label="Regions"', 1)
        markup = markup.replace(">Back to Syria</button>", ">Back to Saudi Arabia</button>")
        markup = markup.replace(
            '<button class="chip" type="button" data-gov-report="monthly">Monthly</button>',
            '<button class="chip" type="button" data-gov-report="monthly">Monthly</button>\n            <button class="chip" type="button" data-gov-report="risk assessment" id="governorate-tra-tab">Country Threat and Risk Assessment</button>',
            1,
        )
    if syria_site and name == "operations-view.html":
        markup = markup.replace('<body class="room-body viewer-page">', '<body class="room-body viewer-page syria-site" data-site="syria">', 1)
        markup = markup.replace('href="/operations"', 'href="/syria"')
        markup = markup.replace("Back to operations room", "Back to Syria")
        markup = markup.replace("Client operations room", "Syria")
    if middle_east_site and name == "operations-view.html":
        markup = markup.replace('<body class="room-body viewer-page">', '<body class="room-body viewer-page middle-east-site" data-site="middle-east">', 1)
        markup = markup.replace('href="/operations"', 'href="/middle-east"')
        markup = markup.replace("Back to operations room", "Back to Middle East")
        markup = markup.replace("Client operations room", "Middle East")
    if ksa_site and name == "operations-view.html":
        markup = markup.replace('<body class="room-body viewer-page">', '<body class="room-body viewer-page ksa-site" data-site="ksa">', 1)
        markup = markup.replace('href="/operations"', 'href="/ksa"')
        markup = markup.replace("Back to operations room", "Back to Saudi Arabia")
        markup = markup.replace("Client operations room", "Saudi Arabia")
    if iraq_site and name == "operations.html":
        markup = markup.replace('<body class="ops-room">', '<body class="ops-room iraq-site" data-site="iraq">', 1)
        markup = markup.replace("Skip to operations room", "Skip to Iraq picture")
        markup = markup.replace(">Countries</button>", ">Iraq</button>", 1)
        markup = markup.replace(">Daily briefs</button>", ">Iraq Daily Brief</button>", 1)
        markup = markup.replace(">Flash Reports</button>", ">Iraq Flash Reports</button>", 1)
        markup = markup.replace(">Weekly briefs</button>", ">Iraq Weekly Brief</button>", 1)
        markup = markup.replace(">Monthly briefs</button>", ">Iraq Monthly Brief</button>", 1)
        markup = markup.replace(
            ">Country Threat and Risk Assessment</button>",
            ">Iraq Country Threat and Risk Assessment</button>",
            1,
        )
        markup = markup.replace(">Back to Syria</button>", ">Back to Iraq</button>")
        markup = markup.replace(
            '<button class="chip" type="button" data-gov-report="monthly">Monthly</button>',
            '<button class="chip" type="button" data-gov-report="monthly">Monthly</button>\n            <button class="chip" type="button" data-gov-report="risk assessment" id="governorate-tra-tab">Country Threat and Risk Assessment</button>',
            1,
        )
    if iraq_site and name == "operations-view.html":
        markup = markup.replace('<body class="room-body viewer-page">', '<body class="room-body viewer-page iraq-site" data-site="iraq">', 1)
        markup = markup.replace('href="/operations"', 'href="/iraq"')
        markup = markup.replace("Back to operations room", "Back to Iraq")
        markup = markup.replace("Client operations room", "Iraq")
    if sudan_site and name == "operations.html":
        markup = markup.replace('<body class="ops-room">', '<body class="ops-room sudan-site" data-site="sudan">', 1)
        markup = markup.replace("Skip to operations room", "Skip to Sudan picture")
        markup = markup.replace(">Countries</button>", ">Sudan</button>", 1)
        markup = markup.replace(">Daily briefs</button>", ">Sudan Daily Brief</button>", 1)
        markup = markup.replace(">Flash Reports</button>", ">Sudan Flash Reports</button>", 1)
        markup = markup.replace(">Weekly briefs</button>", ">Sudan Weekly Brief</button>", 1)
        markup = markup.replace(">Monthly briefs</button>", ">Sudan Monthly Brief</button>", 1)
        markup = markup.replace(
            ">Country Threat and Risk Assessment</button>",
            ">Sudan Country Threat and Risk Assessment</button>",
            1,
        )
        markup = markup.replace(">Governorates</h2>", ">States</h2>", 1)
        markup = markup.replace('aria-label="Governorates"', 'aria-label="States"', 1)
        markup = markup.replace(">Back to Syria</button>", ">Back to Sudan</button>")
        markup = markup.replace(
            '<button class="chip" type="button" data-gov-report="monthly">Monthly</button>',
            '<button class="chip" type="button" data-gov-report="monthly">Monthly</button>\n            <button class="chip" type="button" data-gov-report="risk assessment" id="governorate-tra-tab">Country Threat and Risk Assessment</button>',
            1,
        )
    if sudan_site and name == "operations-view.html":
        markup = markup.replace('<body class="room-body viewer-page">', '<body class="room-body viewer-page sudan-site" data-site="sudan">', 1)
        markup = markup.replace('href="/operations"', 'href="/sudan"')
        markup = markup.replace("Back to operations room", "Back to Sudan")
        markup = markup.replace("Client operations room", "Sudan")
    if kenya_site and name == "operations.html":
        markup = markup.replace('<body class="ops-room">', '<body class="ops-room kenya-site" data-site="kenya">', 1)
        markup = markup.replace("Skip to operations room", "Skip to Kenya picture")
        markup = markup.replace(">Countries</button>", ">Kenya</button>", 1)
        markup = markup.replace(">Daily briefs</button>", ">Kenya Daily Brief</button>", 1)
        markup = markup.replace(">Flash Reports</button>", ">Kenya Flash Reports</button>", 1)
        markup = markup.replace(">Weekly briefs</button>", ">Kenya Weekly Brief</button>", 1)
        markup = markup.replace(">Monthly briefs</button>", ">Kenya Monthly Brief</button>", 1)
        markup = markup.replace(
            ">Country Threat and Risk Assessment</button>",
            ">Kenya Country Threat and Risk Assessment</button>",
            1,
        )
        markup = markup.replace(">Governorates</h2>", ">Counties</h2>", 1)
        markup = markup.replace('aria-label="Governorates"', 'aria-label="Counties"', 1)
        markup = markup.replace(">Back to Syria</button>", ">Back to Kenya</button>")
        markup = markup.replace(
            '<button class="chip" type="button" data-gov-report="monthly">Monthly</button>',
            '<button class="chip" type="button" data-gov-report="monthly">Monthly</button>\n            <button class="chip" type="button" data-gov-report="risk assessment" id="governorate-tra-tab">Country Threat and Risk Assessment</button>',
            1,
        )
    if kenya_site and name == "operations-view.html":
        markup = markup.replace('<body class="room-body viewer-page">', '<body class="room-body viewer-page kenya-site" data-site="kenya">', 1)
        markup = markup.replace('href="/operations"', 'href="/kenya"')
        markup = markup.replace("Back to operations room", "Back to Kenya")
        markup = markup.replace("Client operations room", "Kenya")
    user = portal_auth.current_user() or {}
    user_id = html.escape(str(user.get("id") or ""), quote=True)
    if user_id and "<body " in markup:
        markup = markup.replace("<body ", '<body data-portal-user="' + user_id + '" ', 1)
    elif user_id and "<body>" in markup:
        markup = markup.replace("<body>", '<body data-portal-user="' + user_id + '">', 1)
    response = Response(markup, mimetype="text/html; charset=utf-8")
    response.headers["Cache-Control"] = "no-store"
    return response


def _render_page(name: str, *, notice: str = "", error: str = "") -> Response:
    path = PAGES / name
    if not path.is_file():
        abort(404)
    markup = path.read_text(encoding="utf-8")
    replacements = {
        "__CSRF_TOKEN__": html.escape(portal_reset.csrf_token(), quote=True),
        "__NOTICE__": html.escape(notice or ""),
        "__ERROR__": html.escape(error or ""),
        "__NOTICE_CLASS__": "" if notice else "hidden",
        "__ERROR_CLASS__": "" if error else "hidden",
        "__COPY_CLASS__": "hidden" if notice else "",
    }
    for key, value in replacements.items():
        markup = markup.replace(key, value)
    response = Response(markup, mimetype="text/html; charset=utf-8")
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _request_origin() -> str:
    proto = (request.headers.get("X-Forwarded-Proto") or request.scheme or "https").split(",")[0].strip()
    host = (request.headers.get("X-Forwarded-Host") or request.host or "").split(",")[0].strip()
    if host:
        return f"{proto}://{host}"
    return ""


def _host_tenant() -> dict | None:
    return portal_config.tenant_for_host(request.host)


def _login_redirect(nxt: str) -> Response:
    return redirect("/portal/login?next=" + quote(nxt, safe="/?=&"))


def _safe_next(target: str | None, fallback: str) -> str:
    text = (target or "").strip()
    if not text.startswith("/") or text.startswith("//"):
        return fallback
    if any(char in text for char in "\"'<>\\\n\r"):
        return fallback
    return text


def is_portal_request_path(path: str, host: str | None = None) -> bool:
    value = path or "/"
    if value == "/mcp" or value.startswith("/mcp/"):
        return True
    if value.startswith("/portal") or value.startswith("/api/v1/"):
        return True
    if (
        value in {"/emerald", "/admin", "/operations", "/syria", "/middle-east", "/ksa", "/saudi-arabia", "/iraq", "/republic-of-iraq", "/sudan", "/republic-of-sudan", "/kenya", "/republic-of-kenya", "/geopolitical-news"}
        or value.startswith("/geopolitical-news/")
        or value.startswith("/emerald/")
        or value.startswith("/admin/")
        or value.startswith("/operations/")
        or value.startswith("/syria/")
        or value.startswith("/middle-east/")
        or value.startswith("/ksa/")
        or value.startswith("/saudi-arabia/")
        or value.startswith("/iraq/")
        or value.startswith("/republic-of-iraq/")
        or value.startswith("/sudan/")
        or value.startswith("/republic-of-sudan/")
        or value.startswith("/kenya/")
        or value.startswith("/republic-of-kenya/")
    ):
        return True
    if value.startswith("/static/portal/") or value.startswith("/static/coming-soon/"):
        return True
    if value in {"/sitemap.xml", "/robots.txt"}:
        return True
    tenant = portal_config.tenant_for_host(host)
    if tenant and value in {"/", "/login", "/logout"}:
        return True
    return False


def install(app) -> None:
    secret = (os.environ.get("SESSION_SECRET") or os.environ.get("SECRET_KEY") or "").strip()
    if secret:
        app.secret_key = secret
    elif not app.secret_key:
        app.secret_key = os.environ.get("PORTAL_DEV_SECRET") or "portal-dev-only-change-me"
    app.config.setdefault("PERMANENT_SESSION_LIFETIME", 60 * 60 * 12)
    portal_store.init_db()
    portal_auth.seed_accounts()
    if "portal" not in app.blueprints:
        app.register_blueprint(portal_bp)

    @app.before_request
    def _portal_host_gate():
        tenant = _host_tenant()
        if tenant is None:
            return None
        path = request.path or "/"
        if path == "/login" and request.method in {"GET", "POST"}:
            return portal_login()
        if path == "/logout":
            return portal_logout()
        return None


@portal_bp.get("/portal")
@portal_bp.get("/portal/")
def portal_index() -> Response:
    tenant = _host_tenant() or portal_config.get_tenant("emerald")
    return redirect(str(tenant["portal_path"]))


@portal_bp.get("/emerald")
@portal_bp.get("/emerald/")
def emerald_alias() -> Response:
    return redirect("/portal/emerald")


@portal_bp.get("/portal/login")
def portal_login_page() -> Response:
    nxt = request.args.get("next") or ""
    return _html(
        "login.html",
        syria_signin=portal_syria.syria_login_next(nxt),
        middle_east_signin=portal_middle_east.middle_east_login_next(nxt),
        ksa_signin=portal_ksa.ksa_login_next(nxt),
        iraq_signin=portal_iraq.iraq_login_next(nxt),
        sudan_signin=portal_sudan.sudan_login_next(nxt),
        kenya_signin=portal_kenya.kenya_login_next(nxt),
    )


@portal_bp.route("/portal/login", methods=["POST"])
def portal_login() -> Response:
    portal_auth.seed_accounts()
    tenant = _host_tenant()
    tenant_slug = (
        (request.form.get("tenant") or request.args.get("tenant") or (tenant["slug"] if tenant else "") or "emerald")
        .strip()
        .lower()
    )
    email = request.form.get("email") or ""
    password = request.form.get("password") or ""
    user = portal_auth.authenticate(email, password, tenant_slug or None)
    if user and user.get("role") == "admin":
        fallback = "/portal/admin"
    elif user and portal_auth.is_syria_only_viewer(user):
        fallback = "/syria"
    elif user and portal_auth.is_middle_east_only_viewer(user):
        fallback = "/middle-east"
    elif user and portal_auth.is_ksa_only_viewer(user):
        fallback = "/ksa"
    elif user and portal_auth.is_iraq_only_viewer(user):
        fallback = "/iraq"
    elif user and portal_auth.is_sudan_only_viewer(user):
        fallback = "/sudan"
    elif user and portal_auth.is_kenya_only_viewer(user):
        fallback = "/kenya"
    elif user and user.get("role") == "viewer":
        fallback = "/operations"
    else:
        fallback = "/portal/" + (user["tenant"] if user else tenant_slug or "emerald")
    nxt = _safe_next(request.form.get("next") or request.args.get("next"), fallback)
    wants_json = "application/json" in (request.headers.get("Accept") or "") or request.is_json
    if user is None:
        if wants_json:
            return jsonify({"ok": False, "message": "Those credentials were not accepted."}), 401
        return redirect("/portal/login?error=1&next=" + quote(nxt, safe="/?=&"))
    portal_auth.login_user(user)
    if user.get("role") == "admin" and nxt in {"/", "/portal", "/portal/emerald"}:
        nxt = "/portal/admin" if not _host_tenant() else nxt
    if portal_auth.is_syria_only_viewer(user):
        if nxt in {"/", "/portal", "/portal/emerald", "/operations"} or nxt.startswith("/operations/") or nxt.startswith("/admin") or nxt.startswith("/middle-east") or nxt.startswith("/ksa") or nxt.startswith("/saudi-arabia") or nxt.startswith("/iraq") or nxt.startswith("/republic-of-iraq") or nxt.startswith("/sudan") or nxt.startswith("/republic-of-sudan") or nxt.startswith("/kenya") or nxt.startswith("/republic-of-kenya"):
            nxt = "/syria"
    elif portal_auth.is_middle_east_only_viewer(user):
        if nxt in {"/", "/portal", "/portal/emerald", "/operations"} or nxt.startswith("/operations/") or nxt.startswith("/admin") or nxt.startswith("/syria") or nxt.startswith("/ksa") or nxt.startswith("/saudi-arabia") or nxt.startswith("/iraq") or nxt.startswith("/republic-of-iraq") or nxt.startswith("/sudan") or nxt.startswith("/republic-of-sudan") or nxt.startswith("/kenya") or nxt.startswith("/republic-of-kenya"):
            nxt = "/middle-east"
    elif portal_auth.is_ksa_only_viewer(user):
        if nxt in {"/", "/portal", "/portal/emerald", "/operations"} or nxt.startswith("/operations/") or nxt.startswith("/admin") or nxt.startswith("/syria") or nxt.startswith("/middle-east") or nxt.startswith("/saudi-arabia") or nxt.startswith("/iraq") or nxt.startswith("/republic-of-iraq") or nxt.startswith("/sudan") or nxt.startswith("/republic-of-sudan") or nxt.startswith("/kenya") or nxt.startswith("/republic-of-kenya"):
            nxt = "/ksa" if not nxt.startswith("/saudi-arabia") else portal_ksa.saudi_arabia_alias_target(nxt)
        elif nxt.startswith("/saudi-arabia"):
            nxt = portal_ksa.saudi_arabia_alias_target(nxt)
    elif portal_auth.is_iraq_only_viewer(user):
        if nxt in {"/", "/portal", "/portal/emerald", "/operations"} or nxt.startswith("/operations/") or nxt.startswith("/admin") or nxt.startswith("/syria") or nxt.startswith("/middle-east") or nxt.startswith("/ksa") or nxt.startswith("/saudi-arabia") or nxt.startswith("/republic-of-iraq") or nxt.startswith("/sudan") or nxt.startswith("/republic-of-sudan") or nxt.startswith("/kenya") or nxt.startswith("/republic-of-kenya"):
            nxt = "/iraq" if not nxt.startswith("/republic-of-iraq") else portal_iraq.republic_of_iraq_alias_target(nxt)
        elif nxt.startswith("/republic-of-iraq"):
            nxt = portal_iraq.republic_of_iraq_alias_target(nxt)
    elif portal_auth.is_sudan_only_viewer(user):
        if nxt in {"/", "/portal", "/portal/emerald", "/operations"} or nxt.startswith("/operations/") or nxt.startswith("/admin") or nxt.startswith("/syria") or nxt.startswith("/middle-east") or nxt.startswith("/ksa") or nxt.startswith("/saudi-arabia") or nxt.startswith("/iraq") or nxt.startswith("/republic-of-iraq") or nxt.startswith("/republic-of-sudan") or nxt.startswith("/kenya") or nxt.startswith("/republic-of-kenya"):
            nxt = "/sudan" if not nxt.startswith("/republic-of-sudan") else portal_sudan.republic_of_sudan_alias_target(nxt)
        elif nxt.startswith("/republic-of-sudan"):
            nxt = portal_sudan.republic_of_sudan_alias_target(nxt)
    elif portal_auth.is_kenya_only_viewer(user):
        if nxt in {"/", "/portal", "/portal/emerald", "/operations"} or nxt.startswith("/operations/") or nxt.startswith("/admin") or nxt.startswith("/syria") or nxt.startswith("/middle-east") or nxt.startswith("/ksa") or nxt.startswith("/saudi-arabia") or nxt.startswith("/iraq") or nxt.startswith("/republic-of-iraq") or nxt.startswith("/sudan") or nxt.startswith("/republic-of-sudan") or nxt.startswith("/republic-of-kenya"):
            nxt = "/kenya" if not nxt.startswith("/republic-of-kenya") else portal_kenya.republic_of_kenya_alias_target(nxt)
        elif nxt.startswith("/republic-of-kenya"):
            nxt = portal_kenya.republic_of_kenya_alias_target(nxt)
    elif user.get("role") == "viewer":
        if nxt in {"/", "/portal", "/portal/emerald"}:
            nxt = "/operations"
    if wants_json:
        return jsonify({"ok": True, "role": user["role"], "tenant": user["tenant"], "next": nxt})
    return redirect(nxt)


@portal_bp.get("/portal/forgot-password")
def portal_forgot_password_page() -> Response:
    return _render_page("forgot-password.html")


@portal_bp.post("/portal/forgot-password")
def portal_forgot_password() -> Response:
    if not portal_reset.csrf_ok(request.form.get("csrf_token")):
        return _render_page(
            "forgot-password.html",
            error="The form could not be verified. Refresh the page and try again.",
        ), 400
    result = portal_reset.request_reset(
        request.form.get("email") or "",
        ip=portal_reset.client_ip(request),
    )
    if not result.get("ok"):
        return _render_page(
            "forgot-password.html",
            error=str(result.get("message") or portal_reset.PERSIST_FAILED_MESSAGE),
        )
    return _render_page("forgot-password.html", notice=portal_reset.GENERIC_REQUEST_MESSAGE)


@portal_bp.get("/portal/reset-password")
def portal_reset_password_page() -> Response:
    token = (request.args.get("token") or "").strip()
    if token:
        if portal_reset.remember_reset_token(token):
            return redirect("/portal/reset-password")
        portal_reset.clear_reset_token()
        return redirect("/portal/reset-password?error=1")
    error = ""
    if request.args.get("error") or not portal_reset.token_is_usable(portal_reset.session_reset_token()):
        if request.args.get("error") or not portal_reset.session_reset_token():
            error = portal_reset.GENERIC_TOKEN_MESSAGE
        elif not portal_reset.token_is_usable(portal_reset.session_reset_token()):
            portal_reset.clear_reset_token()
            error = portal_reset.GENERIC_TOKEN_MESSAGE
    if error:
        return _render_page("reset-password.html", error=error)
    return _render_page("reset-password.html")


@portal_bp.post("/portal/reset-password")
def portal_reset_password() -> Response:
    if not portal_reset.csrf_ok(request.form.get("csrf_token")):
        return _render_page(
            "reset-password.html",
            error="The form could not be verified. Refresh the page and try again.",
        ), 400
    result = portal_reset.complete_reset(
        request.form.get("password") or "",
        request.form.get("confirm") or "",
    )
    if result.get("ok"):
        return redirect("/portal/login?reset=1")
    return _render_page("reset-password.html", error=str(result.get("message") or portal_reset.GENERIC_TOKEN_MESSAGE))


@portal_bp.route("/portal/logout", methods=["GET", "POST"])
def portal_logout() -> Response:
    portal_auth.logout_user()
    tenant = _host_tenant()
    if tenant:
        return redirect("/portal/login")
    return redirect("/portal/login")


def _library_response(tenant_slug: str) -> Response:
    tenant = portal_config.get_tenant(tenant_slug)
    if tenant is None:
        abort(404)
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(request.path)
    if not portal_auth.user_can_access_tenant(user, tenant_slug):
        abort(403)
    return _html("library.html")


@portal_bp.get("/portal/<tenant_slug>")
def portal_library(tenant_slug: str) -> Response:
    if tenant_slug in {"login", "logout", "admin", "api", "reports", "operations"}:
        abort(404)
    user = portal_auth.current_user()
    if user and portal_auth.is_syria_only_viewer(user):
        return redirect("/syria")
    if user and portal_auth.is_middle_east_only_viewer(user):
        return redirect("/middle-east")
    if user and portal_auth.is_ksa_only_viewer(user):
        return redirect("/ksa")
    if user and portal_auth.is_iraq_only_viewer(user):
        return redirect("/iraq")
    if user and portal_auth.is_sudan_only_viewer(user):
        return redirect("/sudan")
    if user and portal_auth.is_kenya_only_viewer(user):
        return redirect("/kenya")
    if user and user.get("role") == "viewer":
        return redirect("/operations")
    return _library_response(tenant_slug)


@portal_bp.get("/admin")
@portal_bp.get("/portal/admin")
def portal_admin() -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect("/portal/admin")
    if not portal_auth.can_view_admin_backend(user):
        abort(403)
    return _html("admin.html")


def _admin_page_or_login(next_path: str, template: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(next_path)
    if not portal_auth.can_view_admin_backend(user):
        abort(403)
    return _html(template)


@portal_bp.get("/admin/reports")
@portal_bp.get("/admin/dispatch")
@portal_bp.get("/portal/admin/reports")
@portal_bp.get("/portal/admin/dispatch")
def portal_admin_reports() -> Response:
    return _admin_page_or_login(request.path, "reports.html")


@portal_bp.get("/admin/ops")
@portal_bp.get("/admin/dashboard")
@portal_bp.get("/portal/admin/ops")
@portal_bp.get("/portal/admin/dashboard")
def portal_admin_ops() -> Response:
    return _admin_page_or_login(request.path, "ops.html")


def _global_view_or_login(next_path: str) -> Response:
    if not portal_global.enabled():
        abort(404)
    return _admin_page_or_login(next_path, "global.html")


@portal_bp.get("/admin/global")
@portal_bp.get("/admin/ops/global")
@portal_bp.get("/portal/admin/global")
def portal_admin_global() -> Response:
    return _global_view_or_login(request.path)


@portal_bp.get("/admin/library")
@portal_bp.get("/portal/admin/library")
def portal_admin_library() -> Response:
    return _admin_page_or_login(request.path, "admin-library.html")


@portal_bp.get("/admin/library/<document_id>")
@portal_bp.get("/portal/admin/library/<document_id>")
def portal_admin_library_view(document_id: str) -> Response:
    if document_id in {"file", "uploads", "documents"}:
        abort(404)
    return _admin_page_or_login(request.path, "admin-library-view.html")


def _operations_page_or_login(next_path: str, template: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(next_path)
    if not portal_auth.can_open_operations_room(user):
        abort(403)
    return _html(template)


def _syria_page_or_login(next_path: str, template: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(next_path)
    tenant = (user.get("tenant") or "emerald")
    if not portal_syria.can_open_syria_site(user, tenant):
        abort(403)
    return _html(template, syria_site=True)


def _syria_site_request() -> bool:
    path = request.path or ""
    return path == "/syria" or path.startswith("/syria/")


def _middle_east_page_or_login(next_path: str, template: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(next_path)
    tenant = (user.get("tenant") or "emerald")
    if not portal_middle_east.can_open_middle_east_site(user, tenant):
        abort(403)
    return _html(template, middle_east_site=True)


def _middle_east_site_request() -> bool:
    path = request.path or ""
    return path == "/middle-east" or path.startswith("/middle-east/")


def _ksa_page_or_login(next_path: str, template: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(next_path)
    tenant = (user.get("tenant") or "emerald")
    if not portal_ksa.can_open_ksa_site(user, tenant):
        abort(403)
    return _html(template, ksa_site=True)


def _ksa_site_request() -> bool:
    path = request.path or ""
    return path == "/ksa" or path.startswith("/ksa/")


def _iraq_page_or_login(next_path: str, template: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(next_path)
    tenant = (user.get("tenant") or "emerald")
    if not portal_iraq.can_open_iraq_site(user, tenant):
        abort(403)
    return _html(template, iraq_site=True)


def _iraq_site_request() -> bool:
    path = request.path or ""
    return path == "/iraq" or path.startswith("/iraq/")


def _sudan_page_or_login(next_path: str, template: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(next_path)
    tenant = (user.get("tenant") or "emerald")
    if not portal_sudan.can_open_sudan_site(user, tenant):
        abort(403)
    return _html(template, sudan_site=True)


def _sudan_site_request() -> bool:
    path = request.path or ""
    return path == "/sudan" or path.startswith("/sudan/")


def _kenya_page_or_login(next_path: str, template: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(next_path)
    tenant = (user.get("tenant") or "emerald")
    if not portal_kenya.can_open_kenya_site(user, tenant):
        abort(403)
    return _html(template, kenya_site=True)


def _kenya_site_request() -> bool:
    path = request.path or ""
    return path == "/kenya" or path.startswith("/kenya/")


def _geopolitical_site() -> str:
    tenant = _host_tenant()
    if tenant and tenant.get("slug") == "emerald":
        return "emerald"
    return "georisk"


def _geopolitical_actor() -> tuple[dict | None, Response | None]:
    user = portal_auth.current_user()
    if user is not None and (portal_auth.is_admin(user) or portal_auth.is_viewer(user)):
        return user, None
    if _geopolitical_site() == "georisk":
        import preview_lock

        if preview_lock.lock_enabled() and preview_lock._authorized():
            return {"id": "preview", "role": "viewer", "tenant": "emerald"}, None
    if request.path.startswith("/geopolitical-news/api/") or request.path.endswith("/file"):
        return None, (jsonify({"ok": False, "message": "Sign in is required."}), 401)
    nxt = request.path or "/geopolitical-news"
    if request.query_string:
        nxt += "?" + request.query_string.decode("utf-8", "replace")
    if _geopolitical_site() == "georisk":
        import preview_lock

        if preview_lock.lock_enabled():
            return None, redirect("/login?next=" + quote(nxt, safe="/?=&"))
    return None, _login_redirect(nxt)


def _geopolitical_tenants(user: dict | None) -> list[str]:
    tenants = ["emerald", "georiskglobal"]
    slug = str((user or {}).get("tenant") or "").strip().lower()
    if slug and slug not in tenants:
        tenants.append(slug)
    return tenants


@portal_bp.get("/geopolitical-news")
@portal_bp.get("/geopolitical-news/")
def geopolitical_news_page() -> Response:
    _user, error = _geopolitical_actor()
    if error:
        return error
    path = PAGES / "geopolitical-news.html"
    # The page lives with the other static files, not in the portal template folder.
    static_path = Path(__file__).resolve().parent / "static" / "geopolitical-news.html"
    markup = static_path.read_text(encoding="utf-8") if static_path.is_file() else path.read_text(encoding="utf-8")
    markup = markup.replace('data-site="SITE_KIND"', 'data-site="' + _geopolitical_site() + '"', 1)
    response = Response(markup, mimetype="text/html; charset=utf-8")
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    return response


@portal_bp.get("/geopolitical-news/api/headlines")
def geopolitical_news_headlines() -> Response:
    _user, error = _geopolitical_actor()
    if error:
        return error
    import geopolitical_news

    payload = geopolitical_news.headline_payload(
        request.args.get("region") or "",
        request.args.get("country") or "",
    )
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    return response


@portal_bp.get("/geopolitical-news/api/reports")
def geopolitical_news_reports() -> Response:
    user, error = _geopolitical_actor()
    if error:
        return error
    import geopolitical_news

    documents = []
    seen = set()
    for tenant in _geopolitical_tenants(user):
        for item in geopolitical_news.list_reports(
            tenant,
            doc_type=request.args.get("type") or request.args.get("doc_type") or "",
            month=request.args.get("month") or "",
        ):
            if item.get("id") in seen:
                continue
            seen.add(item.get("id"))
            documents.append(item)
    documents.sort(key=lambda item: str(item.get("document_date") or ""), reverse=True)
    response = jsonify({"ok": True, "documents": documents, "count": len(documents), "empty": not documents})
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    return response


@portal_bp.get("/geopolitical-news/library/<document_id>/file")
def geopolitical_news_file(document_id: str) -> Response:
    user, error = _geopolitical_actor()
    if error:
        return error
    import geopolitical_news

    document = None
    for tenant in _geopolitical_tenants(user):
        document = geopolitical_news.report_document(document_id, tenant)
        if document is not None:
            break
    if document is None:
        return jsonify({"ok": False, "message": "Document not found."}), 404
    return _library_file_response_for_operations(document_id)


@portal_bp.get("/operations")
@portal_bp.get("/operations/")
@portal_bp.get("/portal/operations")
def portal_operations_room() -> Response:
    return _operations_page_or_login(request.path, "operations.html")


@portal_bp.get("/operations/commercial")
@portal_bp.get("/portal/operations/commercial")
def portal_operations_commercial() -> Response:
    return _operations_page_or_login(request.path, "operations.html")


@portal_bp.get("/operations/reports/<document_id>")
@portal_bp.get("/portal/operations/reports/<document_id>")
def portal_operations_report_view(document_id: str) -> Response:
    return _operations_page_or_login(request.path, "operations-view.html")


@portal_bp.get("/syria")
@portal_bp.get("/syria/")
def portal_syria_home() -> Response:
    return _syria_page_or_login("/syria", "operations.html")


@portal_bp.get("/syria/reports/<document_id>")
def portal_syria_report_view(document_id: str) -> Response:
    return _syria_page_or_login(request.path, "operations-view.html")


@portal_bp.get("/syria/<path:rest>")
def portal_syria_subpage(rest: str) -> Response:
    if rest.startswith("api/") or rest.startswith("library/") or rest.startswith("reports/"):
        abort(404)
    return _syria_page_or_login(request.path, "operations.html")


@portal_bp.get("/middle-east")
@portal_bp.get("/middle-east/")
def portal_middle_east_home() -> Response:
    return _middle_east_page_or_login("/middle-east", "operations.html")


@portal_bp.get("/middle-east/reports/<document_id>")
def portal_middle_east_report_view(document_id: str) -> Response:
    return _middle_east_page_or_login(request.path, "operations-view.html")


@portal_bp.get("/middle-east/<path:rest>")
def portal_middle_east_subpage(rest: str) -> Response:
    if rest.startswith("api/") or rest.startswith("library/") or rest.startswith("reports/"):
        abort(404)
    if rest.strip("/").lower() in {"tra", "risk", "assessment"}:
        return redirect("/middle-east")
    return _middle_east_page_or_login(request.path, "operations.html")


@portal_bp.get("/saudi-arabia")
@portal_bp.get("/saudi-arabia/")
@portal_bp.get("/saudi-arabia/<path:rest>")
def portal_saudi_arabia_alias(rest: str = "") -> Response:
    target = "/ksa" if not rest else "/ksa/" + rest
    query = request.query_string.decode("utf-8")
    if query:
        target += "?" + query
    return redirect(target, code=302)


@portal_bp.get("/ksa")
@portal_bp.get("/ksa/")
def portal_ksa_home() -> Response:
    return _ksa_page_or_login("/ksa", "operations.html")


@portal_bp.get("/ksa/reports/<document_id>")
def portal_ksa_report_view(document_id: str) -> Response:
    return _ksa_page_or_login(request.path, "operations-view.html")


@portal_bp.get("/ksa/<path:rest>")
def portal_ksa_subpage(rest: str) -> Response:
    if rest.startswith("api/") or rest.startswith("library/") or rest.startswith("reports/"):
        abort(404)
    return _ksa_page_or_login(request.path, "operations.html")


@portal_bp.get("/republic-of-iraq")
@portal_bp.get("/republic-of-iraq/")
@portal_bp.get("/republic-of-iraq/<path:rest>")
def portal_republic_of_iraq_alias(rest: str = "") -> Response:
    target = "/iraq" if not rest else "/iraq/" + rest
    query = request.query_string.decode("utf-8")
    if query:
        target += "?" + query
    return redirect(target, code=302)


@portal_bp.get("/iraq")
@portal_bp.get("/iraq/")
def portal_iraq_home() -> Response:
    return _iraq_page_or_login("/iraq", "operations.html")


@portal_bp.get("/iraq/reports/<document_id>")
def portal_iraq_report_view(document_id: str) -> Response:
    return _iraq_page_or_login(request.path, "operations-view.html")


@portal_bp.get("/iraq/<path:rest>")
def portal_iraq_subpage(rest: str) -> Response:
    if rest.startswith("api/") or rest.startswith("library/") or rest.startswith("reports/"):
        abort(404)
    return _iraq_page_or_login(request.path, "operations.html")


@portal_bp.get("/republic-of-sudan")
@portal_bp.get("/republic-of-sudan/")
@portal_bp.get("/republic-of-sudan/<path:rest>")
def portal_republic_of_sudan_alias(rest: str = "") -> Response:
    target = "/sudan" if not rest else "/sudan/" + rest
    query = request.query_string.decode("utf-8")
    if query:
        target += "?" + query
    return redirect(target, code=302)


@portal_bp.get("/sudan")
@portal_bp.get("/sudan/")
def portal_sudan_home() -> Response:
    return _sudan_page_or_login("/sudan", "operations.html")


@portal_bp.get("/sudan/reports/<document_id>")
def portal_sudan_report_view(document_id: str) -> Response:
    return _sudan_page_or_login(request.path, "operations-view.html")


@portal_bp.get("/sudan/<path:rest>")
def portal_sudan_subpage(rest: str) -> Response:
    if rest.startswith("api/") or rest.startswith("library/") or rest.startswith("reports/"):
        abort(404)
    return _sudan_page_or_login(request.path, "operations.html")


@portal_bp.get("/republic-of-kenya")
@portal_bp.get("/republic-of-kenya/")
@portal_bp.get("/republic-of-kenya/<path:rest>")
def portal_republic_of_kenya_alias(rest: str = "") -> Response:
    target = "/kenya" if not rest else "/kenya/" + rest
    query = request.query_string.decode("utf-8")
    if query:
        target += "?" + query
    return redirect(target, code=302)


@portal_bp.get("/kenya")
@portal_bp.get("/kenya/")
def portal_kenya_home() -> Response:
    return _kenya_page_or_login("/kenya", "operations.html")


@portal_bp.get("/kenya/reports/<document_id>")
def portal_kenya_report_view(document_id: str) -> Response:
    return _kenya_page_or_login(request.path, "operations-view.html")


@portal_bp.get("/kenya/<path:rest>")
def portal_kenya_subpage(rest: str) -> Response:
    if rest.startswith("api/") or rest.startswith("library/") or rest.startswith("reports/"):
        abort(404)
    return _kenya_page_or_login(request.path, "operations.html")


def _operations_actor() -> tuple[dict | None, Response | None]:
    user = portal_auth.current_user()
    if user is None:
        return None, (jsonify({"ok": False, "message": "Sign in is required."}), 401)
    if _syria_site_request():
        tenant = (user.get("tenant") or "emerald")
        if not portal_syria.can_open_syria_site(user, tenant):
            return None, (jsonify({"ok": False, "message": "Syria site access is required."}), 403)
        return user, None
    if _middle_east_site_request():
        tenant = (user.get("tenant") or "emerald")
        if not portal_middle_east.can_open_middle_east_site(user, tenant):
            return None, (jsonify({"ok": False, "message": "Middle East site access is required."}), 403)
        return user, None
    if _ksa_site_request():
        tenant = (user.get("tenant") or "emerald")
        if not portal_ksa.can_open_ksa_site(user, tenant):
            return None, (jsonify({"ok": False, "message": "Saudi Arabia site access is required."}), 403)
        return user, None
    if _iraq_site_request():
        tenant = (user.get("tenant") or "emerald")
        if not portal_iraq.can_open_iraq_site(user, tenant):
            return None, (jsonify({"ok": False, "message": "Iraq site access is required."}), 403)
        return user, None
    if _sudan_site_request():
        tenant = (user.get("tenant") or "emerald")
        if not portal_sudan.can_open_sudan_site(user, tenant):
            return None, (jsonify({"ok": False, "message": "Sudan site access is required."}), 403)
        return user, None
    if _kenya_site_request():
        tenant = (user.get("tenant") or "emerald")
        if not portal_kenya.can_open_kenya_site(user, tenant):
            return None, (jsonify({"ok": False, "message": "Kenya site access is required."}), 403)
        return user, None
    if not portal_auth.can_open_operations_room(user):
        return None, (jsonify({"ok": False, "message": "Operations room access is required."}), 403)
    return user, None


@portal_bp.get("/portal/api/operations")
@portal_bp.get("/operations/api")
@portal_bp.get("/syria/api")
@portal_bp.get("/portal/api/syria")
@portal_bp.get("/middle-east/api")
@portal_bp.get("/portal/api/middle-east")
@portal_bp.get("/ksa/api")
@portal_bp.get("/portal/api/ksa")
@portal_bp.get("/iraq/api")
@portal_bp.get("/portal/api/iraq")
@portal_bp.get("/sudan/api")
@portal_bp.get("/portal/api/sudan")
@portal_bp.get("/kenya/api")
@portal_bp.get("/portal/api/kenya")
def operations_room_payload() -> Response:
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    if (user or {}).get("role") == "admin":
        tenant = (request.args.get("tenant") or tenant or "emerald").strip().lower()
    started = time.perf_counter()
    payload = portal_ops_room.room_payload(tenant)
    room_ms = (time.perf_counter() - started) * 1000
    mark = time.perf_counter()
    payload["client_directory"] = portal_clients.directory_payload(tenant)
    payload["country_slots"] = portal_clients.country_report_slots(
        tenant, documents=((payload.get("library") or {}).get("documents") or None)
    )
    payload["proposals"] = portal_proposals.list_proposals(tenant)
    library_ms = (time.perf_counter() - mark) * 1000
    try:
        scope = portal_ops_home.viewer_scope(user, tenant, request.args.get("client") or "")
        payload = portal_ops_home.apply_scope(payload, scope, tenant)
    except portal_ops_home.HomeError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    if scope.get("can_switch"):
        payload["client_switcher"] = portal_clients.directory_payload(tenant)
    if _syria_site_request():
        payload = portal_syria.filter_payload(payload, tenant)
        payload["viewer"] = dict(payload.get("viewer") or {})
        payload["viewer"]["syria_only"] = portal_auth.is_syria_only_viewer(user)
        payload["viewer"]["can_open_operations"] = portal_auth.can_open_operations_room(user)
    if _middle_east_site_request():
        payload = portal_middle_east.filter_payload(payload, tenant)
        payload["viewer"] = dict(payload.get("viewer") or {})
        payload["viewer"]["middle_east_only"] = portal_auth.is_middle_east_only_viewer(user)
        payload["viewer"]["can_open_operations"] = portal_auth.can_open_operations_room(user)
    if _ksa_site_request():
        payload = portal_ksa.filter_payload(payload, tenant)
        payload["viewer"] = dict(payload.get("viewer") or {})
        payload["viewer"]["ksa_only"] = portal_auth.is_ksa_only_viewer(user)
        payload["viewer"]["can_open_operations"] = portal_auth.can_open_operations_room(user)
    if _iraq_site_request():
        payload = portal_iraq.filter_payload(payload, tenant)
        payload["viewer"] = dict(payload.get("viewer") or {})
        payload["viewer"]["iraq_only"] = portal_auth.is_iraq_only_viewer(user)
        payload["viewer"]["can_open_operations"] = portal_auth.can_open_operations_room(user)
    if _sudan_site_request():
        payload = portal_sudan.filter_payload(payload, tenant)
        payload["viewer"] = dict(payload.get("viewer") or {})
        payload["viewer"]["sudan_only"] = portal_auth.is_sudan_only_viewer(user)
        payload["viewer"]["can_open_operations"] = portal_auth.can_open_operations_room(user)
    if _kenya_site_request():
        payload = portal_kenya.filter_payload(payload, tenant)
        payload["viewer"] = dict(payload.get("viewer") or {})
        payload["viewer"]["kenya_only"] = portal_auth.is_kenya_only_viewer(user)
        payload["viewer"]["can_open_operations"] = portal_auth.can_open_operations_room(user)
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    total_ms = (time.perf_counter() - started) * 1000
    response.headers["Server-Timing"] = (
        f"room;dur={room_ms:.1f}, library;dur={library_ms:.1f}, total;dur={total_ms:.1f}"
    )
    return response


@portal_bp.get("/portal/api/operations/live")
@portal_bp.get("/operations/api/live")
@portal_bp.get("/syria/api/live")
@portal_bp.get("/middle-east/api/live")
@portal_bp.get("/ksa/api/live")
@portal_bp.get("/iraq/api/live")
@portal_bp.get("/sudan/api/live")
@portal_bp.get("/kenya/api/live")
def operations_live_payload() -> Response:
    """Refresh unverified live events after the stored operations picture has loaded."""
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    if (user or {}).get("role") == "admin":
        tenant = (request.args.get("tenant") or tenant or "emerald").strip().lower()
    live = portal_ops_room._sanitize_live(portal_ops.live_reported_events(limit=80))
    try:
        scope = portal_ops_home.viewer_scope(user, tenant, request.args.get("client") or "")
    except portal_ops_home.HomeError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    area_ids = list(scope.get("area_ids") or [])
    if scope.get("client") and area_ids:
        live = dict(live)
        live["events"] = [item for item in (live.get("events") or []) if set(item.get("areas") or []) & set(area_ids)]
        live["operational"] = [item for item in (live.get("operational") or []) if set(item.get("areas") or []) & set(area_ids)]
        live["count"] = len(live["events"])
    if _syria_site_request():
        live = portal_syria.filter_live(live)
    if _middle_east_site_request():
        live = portal_middle_east.filter_live(live)
    if _ksa_site_request():
        live = portal_ksa.filter_live(live)
    if _iraq_site_request():
        live = portal_iraq.filter_live(live)
    if _sudan_site_request():
        live = portal_sudan.filter_live(live)
    if _kenya_site_request():
        live = portal_kenya.filter_live(live)
    response = jsonify({"ok": True, "live": live})
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/portal/api/operations/hormuz")
@portal_bp.get("/operations/api/hormuz")
@portal_bp.get("/middle-east/api/hormuz")
def operations_hormuz_map() -> Response:
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    if (user or {}).get("role") == "admin":
        tenant = (request.args.get("tenant") or tenant or "emerald").strip().lower()
    response = jsonify(portal_ops_room.hormuz_map_payload(tenant=tenant))
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/portal/api/operations/library")
@portal_bp.get("/syria/api/library")
@portal_bp.get("/middle-east/api/library")
@portal_bp.get("/ksa/api/library")
@portal_bp.get("/iraq/api/library")
@portal_bp.get("/sudan/api/library")
@portal_bp.get("/kenya/api/library")
def operations_library_list() -> Response:
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    region = request.args.get("region")
    doc_type = request.args.get("doc_type") or request.args.get("type")
    date_from = request.args.get("from") or request.args.get("date_from") or request.args.get("date")
    date_to = request.args.get("to") or request.args.get("date_to") or request.args.get("date")
    query = request.args.get("q")
    governorate = request.args.get("governorate")
    include_governorates = _syria_site_request() and not governorate
    ksa_region = ""
    if _ksa_site_request():
        import saudi_regions

        ksa_region = saudi_regions.normalize_region(governorate or region or "")
        if ksa_region or (region and document_library.normalize_region(region) == "Saudi Arabia") or not region:
            region = None
            governorate = None
            include_governorates = True
    iraq_governorate = ""
    if _iraq_site_request():
        import iraq_governorates

        iraq_governorate = iraq_governorates.normalize_governorate(governorate or region or "")
        if iraq_governorate or (region and document_library.normalize_region(region) == "Iraq") or not region:
            region = None
            governorate = None
            include_governorates = True
    sudan_state = ""
    if _sudan_site_request():
        import sudan_states

        sudan_state = sudan_states.normalize_state(governorate or region or "")
        if sudan_state or (region and document_library.normalize_region(region) == "Sudan") or not region:
            region = None
            governorate = None
            include_governorates = True
    kenya_county = ""
    if _kenya_site_request():
        import kenya_counties

        kenya_county = kenya_counties.normalize_county(governorate or region or "")
        if kenya_county or (region and document_library.normalize_region(region) == "Kenya") or not region:
            region = None
            governorate = None
            include_governorates = True
    documents = portal_ops_room.list_showcase_documents(
        tenant,
        region=region,
        doc_type=doc_type,
        date_from=date_from,
        date_to=date_to,
        query=query,
        client=request.args.get("client"),
        governorate=governorate,
        include_governorates=include_governorates,
    )
    wanted_region = document_library.normalize_region(region) if region else None
    if _syria_site_request() and wanted_region == "Syria" and not governorate:
        seen = {item.get("id") for item in documents}
        for item in portal_ops_room.list_showcase_documents(
            tenant,
            region="Deir ez-Zor",
            doc_type=doc_type,
            date_from=date_from,
            date_to=date_to,
            query=query,
            client=request.args.get("client"),
            include_governorates=True,
        ):
            if item.get("id") not in seen:
                documents.append(item)
                seen.add(item.get("id"))
    try:
        scope = portal_ops_home.viewer_scope(user, tenant, request.args.get("client") or "")
    except portal_ops_home.HomeError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    if scope.get("client"):
        allowed = {item.get("id") for item in portal_clients.documents_for_client(tenant, scope["client"])}
        documents = [item for item in documents if item.get("id") in allowed]
    if _syria_site_request():
        documents = portal_syria.rewrite_documents(documents)
    if _middle_east_site_request():
        documents = portal_middle_east.rewrite_documents(documents)
    if _ksa_site_request():
        documents = portal_ksa.rewrite_documents(documents)
        if ksa_region:
            documents = [item for item in documents if portal_ksa.document_matches_region(item, ksa_region)]
    if _iraq_site_request():
        documents = portal_iraq.rewrite_documents(documents)
        if iraq_governorate:
            documents = [item for item in documents if portal_iraq.document_matches_governorate(item, iraq_governorate)]
    if _sudan_site_request():
        documents = portal_sudan.rewrite_documents(documents)
        if sudan_state:
            documents = [item for item in documents if portal_sudan.document_matches_state(item, sudan_state)]
    if _kenya_site_request():
        documents = portal_kenya.rewrite_documents(documents)
        if kenya_county:
            documents = [item for item in documents if portal_kenya.document_matches_county(item, kenya_county)]
    month = (request.args.get("month") or "").strip()
    if month:
        documents = [item for item in documents if str(item.get("document_date") or "").startswith(month[:7])]
    try:
        page = max(1, int(request.args.get("page") or 1))
        page_size = max(1, min(int(request.args.get("page_size") or 40), 100))
    except ValueError:
        page, page_size = 1, 40
    total = len(documents)
    start = (page - 1) * page_size
    page_docs = documents[start : start + page_size]
    response = jsonify(
        {
            "ok": True,
            "documents": page_docs,
            "clients": portal_ops_room.client_sections(documents),
            "client_names": sorted({(item.get("client") or "General issue") for item in documents}),
            "regions": sorted({item.get("region") for item in documents if item.get("region")}),
            "count": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/portal/api/operations/clients")
@portal_bp.get("/syria/api/clients")
@portal_bp.get("/middle-east/api/clients")
@portal_bp.get("/ksa/api/clients")
@portal_bp.get("/iraq/api/clients")
@portal_bp.get("/sudan/api/clients")
@portal_bp.get("/kenya/api/clients")
def operations_client_directory() -> Response:
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    try:
        scope = portal_ops_home.viewer_scope(user, tenant, request.args.get("client") or "")
    except portal_ops_home.HomeError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    payload = portal_clients.directory_payload(tenant)
    if scope.get("client"):
        payload = {"ok": True, "clients": [scope["client"]], "weekly_recipients": []}
    if _syria_site_request():
        payload = dict(payload)
        payload["clients"] = [item for item in (payload.get("clients") or []) if portal_syria.client_covers_syria(item)]
    if _middle_east_site_request():
        payload = dict(payload)
        payload["clients"] = [item for item in (payload.get("clients") or []) if portal_middle_east.client_covers_middle_east(item)]
    if _ksa_site_request():
        payload = dict(payload)
        payload["clients"] = [item for item in (payload.get("clients") or []) if portal_ksa.client_covers_saudi(item)]
    if _iraq_site_request():
        payload = dict(payload)
        payload["clients"] = [item for item in (payload.get("clients") or []) if portal_iraq.client_covers_iraq(item)]
    if _sudan_site_request():
        payload = dict(payload)
        payload["clients"] = [item for item in (payload.get("clients") or []) if portal_sudan.client_covers_sudan(item)]
    if _kenya_site_request():
        payload = dict(payload)
        payload["clients"] = [item for item in (payload.get("clients") or []) if portal_kenya.client_covers_kenya(item)]
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/portal/api/operations/clients/<slug>")
@portal_bp.get("/syria/api/clients/<slug>")
@portal_bp.get("/middle-east/api/clients/<slug>")
@portal_bp.get("/ksa/api/clients/<slug>")
@portal_bp.get("/iraq/api/clients/<slug>")
@portal_bp.get("/sudan/api/clients/<slug>")
@portal_bp.get("/kenya/api/clients/<slug>")
def operations_client_section(slug: str) -> Response:
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    try:
        scope = portal_ops_home.viewer_scope(user, tenant)
        if scope.get("client") and portal_clients.slugify(slug) != scope["client"]["slug"]:
            return jsonify({"ok": False, "message": "This client section is not available for this account."}), 403
        payload = portal_clients.client_section(tenant, slug)
        payload["proposals"] = portal_proposals.proposals_for_client(tenant, slug)
        if _syria_site_request():
            client = portal_clients.get_client(tenant, slug)
            if not portal_syria.client_covers_syria(client):
                return jsonify({"ok": False, "message": "This client section is not available on the Syria site."}), 403
            documents = portal_syria.rewrite_documents(payload.get("documents") or [])
            payload["documents"] = documents
        if _middle_east_site_request():
            client = portal_clients.get_client(tenant, slug)
            if not portal_middle_east.client_covers_middle_east(client):
                return jsonify({"ok": False, "message": "This client section is not available on the Middle East site."}), 403
            documents = portal_middle_east.rewrite_documents(payload.get("documents") or [])
            payload["documents"] = documents
        if _ksa_site_request():
            client = portal_clients.get_client(tenant, slug)
            if not portal_ksa.client_covers_saudi(client):
                return jsonify({"ok": False, "message": "This client section is not available on the Saudi Arabia site."}), 403
            documents = portal_ksa.rewrite_documents(payload.get("documents") or [])
            payload["documents"] = documents
        if _iraq_site_request():
            client = portal_clients.get_client(tenant, slug)
            if not portal_iraq.client_covers_iraq(client):
                return jsonify({"ok": False, "message": "This client section is not available on the Iraq site."}), 403
            documents = portal_iraq.rewrite_documents(payload.get("documents") or [])
            payload["documents"] = documents
        if _sudan_site_request():
            client = portal_clients.get_client(tenant, slug)
            if not portal_sudan.client_covers_sudan(client):
                return jsonify({"ok": False, "message": "This client section is not available on the Sudan site."}), 403
            documents = portal_sudan.rewrite_documents(payload.get("documents") or [])
            payload["documents"] = documents
        if _kenya_site_request():
            client = portal_clients.get_client(tenant, slug)
            if not portal_kenya.client_covers_kenya(client):
                return jsonify({"ok": False, "message": "This client section is not available on the Kenya site."}), 403
            documents = portal_kenya.rewrite_documents(payload.get("documents") or [])
            payload["documents"] = documents
    except portal_ops_home.HomeError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    except portal_clients.ClientError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/api/v1/ops-room/clients")
@portal_bp.get("/portal/api/admin/operations/clients")
def api_list_ops_clients() -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    return jsonify(portal_clients.directory_payload(tenant))


@portal_bp.post("/api/v1/ops-room/clients")
@portal_bp.put("/api/v1/ops-room/clients")
@portal_bp.post("/portal/api/admin/operations/clients")
def api_save_ops_client() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The client body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    try:
        if isinstance(payload.get("clients"), list):
            stored = portal_clients.save_clients(tenant, payload["clients"])
            return jsonify({"ok": True, "clients": stored})
        stored = portal_clients.save_client(tenant, payload)
    except portal_clients.ClientError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "client": stored})


@portal_bp.post("/api/v1/ops-room/clients/<slug>/logo")
@portal_bp.put("/api/v1/ops-room/clients/<slug>/logo")
@portal_bp.post("/portal/api/admin/operations/clients/<slug>/logo")
def api_save_ops_client_logo(slug: str) -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    uploaded = request.files.get("file") or request.files.get("logo")
    if uploaded is None:
        return jsonify({"ok": False, "message": "A logo file is required."}), 400
    content_type = (uploaded.mimetype or "").split(";")[0].strip().lower()
    try:
        stored = portal_clients.store_logo(tenant, slug, uploaded.read(), content_type)
    except portal_clients.ClientError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "client": stored})


@portal_bp.get("/portal/api/operations/clients/<slug>/logo")
@portal_bp.get("/operations/clients/<slug>/logo")
def operations_client_logo(slug: str) -> Response:
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    loaded = portal_clients.read_logo(tenant, slug)
    if loaded is None:
        return jsonify({"ok": False, "message": "Logo not found."}), 404
    payload, content_type = loaded
    response = Response(payload, mimetype=content_type)
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/portal/api/operations/proposals")
def operations_proposals() -> Response:
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    response = jsonify({"ok": True, "proposals": portal_proposals.list_proposals(tenant)})
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/api/v1/ops-room/proposals")
@portal_bp.get("/portal/api/admin/operations/proposals")
def api_list_proposals() -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    return jsonify({"ok": True, "proposals": portal_proposals.list_proposals(tenant)})


@portal_bp.post("/api/v1/ops-room/proposals")
@portal_bp.put("/api/v1/ops-room/proposals")
@portal_bp.post("/portal/api/admin/operations/proposals")
def api_save_proposal() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The proposal body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    try:
        if isinstance(payload.get("sections"), list):
            stored = portal_proposals.save_pack(tenant, payload)
            return jsonify({"ok": True, "proposals": stored})
        if isinstance(payload.get("proposals"), list):
            stored = portal_proposals.save_proposals(tenant, payload["proposals"])
            return jsonify({"ok": True, "proposals": stored})
        stored = portal_proposals.save_proposal(tenant, payload)
    except portal_proposals.ProposalError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "proposal": stored})


@portal_bp.get("/portal/api/operations/library/<document_id>")
@portal_bp.get("/operations/library/<document_id>")
@portal_bp.get("/syria/api/library/<document_id>")
@portal_bp.get("/syria/library/<document_id>")
@portal_bp.get("/middle-east/api/library/<document_id>")
@portal_bp.get("/middle-east/library/<document_id>")
@portal_bp.get("/ksa/api/library/<document_id>")
@portal_bp.get("/ksa/library/<document_id>")
@portal_bp.get("/iraq/api/library/<document_id>")
@portal_bp.get("/iraq/library/<document_id>")
@portal_bp.get("/sudan/api/library/<document_id>")
@portal_bp.get("/sudan/library/<document_id>")
@portal_bp.get("/kenya/api/library/<document_id>")
@portal_bp.get("/kenya/library/<document_id>")
def operations_library_document(document_id: str) -> Response:
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    document = document_library.get_document(document_id)
    if document is None or document.get("tenant") != tenant or not portal_ops_room.document_visible(document, tenant):
        return jsonify({"ok": False, "message": "Document not found."}), 404
    try:
        scope = portal_ops_home.viewer_scope(user, tenant)
    except portal_ops_home.HomeError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    if scope.get("client"):
        allowed = {item.get("id") for item in portal_clients.documents_for_client(tenant, scope["client"])}
        if document_id not in allowed:
            return jsonify({"ok": False, "message": "Document not found."}), 404
    showcase = portal_ops_room.showcase_document(document)
    if _syria_site_request():
        if not portal_syria.document_is_syria(showcase):
            return jsonify({"ok": False, "message": "Document not found."}), 404
        showcase = portal_syria.rewrite_document(showcase)
    if _middle_east_site_request():
        if not portal_middle_east.document_is_middle_east(showcase):
            return jsonify({"ok": False, "message": "Document not found."}), 404
        showcase = portal_middle_east.rewrite_document(showcase)
    if _ksa_site_request():
        if not portal_ksa.document_is_saudi(showcase):
            return jsonify({"ok": False, "message": "Document not found."}), 404
        showcase = portal_ksa.rewrite_document(showcase)
    if _iraq_site_request():
        if not portal_iraq.document_is_iraq(showcase):
            return jsonify({"ok": False, "message": "Document not found."}), 404
        showcase = portal_iraq.rewrite_document(showcase)
    if _sudan_site_request():
        if not portal_sudan.document_is_sudan(showcase):
            return jsonify({"ok": False, "message": "Document not found."}), 404
        showcase = portal_sudan.rewrite_document(showcase)
    if _kenya_site_request():
        if not portal_kenya.document_is_kenya(showcase):
            return jsonify({"ok": False, "message": "Document not found."}), 404
        showcase = portal_kenya.rewrite_document(showcase)
    response = jsonify({"ok": True, "document": showcase})
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/portal/api/operations/library/<document_id>/file")
@portal_bp.get("/operations/library/<document_id>/file")
@portal_bp.get("/syria/api/library/<document_id>/file")
@portal_bp.get("/syria/library/<document_id>/file")
@portal_bp.get("/middle-east/api/library/<document_id>/file")
@portal_bp.get("/middle-east/library/<document_id>/file")
@portal_bp.get("/ksa/api/library/<document_id>/file")
@portal_bp.get("/ksa/library/<document_id>/file")
@portal_bp.get("/iraq/api/library/<document_id>/file")
@portal_bp.get("/iraq/library/<document_id>/file")
@portal_bp.get("/sudan/api/library/<document_id>/file")
@portal_bp.get("/sudan/library/<document_id>/file")
@portal_bp.get("/kenya/api/library/<document_id>/file")
@portal_bp.get("/kenya/library/<document_id>/file")
def operations_library_file(document_id: str) -> Response:
    user, error = _operations_actor()
    if error:
        return error
    tenant = (user or {}).get("tenant") or "emerald"
    document = document_library.get_document(document_id)
    if document is None or document.get("tenant") != tenant or not portal_ops_room.document_visible(document, tenant):
        return jsonify({"ok": False, "message": "Document not found."}), 404
    try:
        scope = portal_ops_home.viewer_scope(user, tenant)
    except portal_ops_home.HomeError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    if scope.get("client"):
        allowed = {item.get("id") for item in portal_clients.documents_for_client(tenant, scope["client"])}
        if document_id not in allowed:
            return jsonify({"ok": False, "message": "Document not found."}), 404
    if _syria_site_request() and not portal_syria.document_is_syria(document):
        return jsonify({"ok": False, "message": "Document not found."}), 404
    if _middle_east_site_request() and not portal_middle_east.document_is_middle_east(document):
        return jsonify({"ok": False, "message": "Document not found."}), 404
    if _ksa_site_request() and not portal_ksa.document_is_saudi(document):
        return jsonify({"ok": False, "message": "Document not found."}), 404
    if _iraq_site_request() and not portal_iraq.document_is_iraq(document):
        return jsonify({"ok": False, "message": "Document not found."}), 404
    if _sudan_site_request() and not portal_sudan.document_is_sudan(document):
        return jsonify({"ok": False, "message": "Document not found."}), 404
    if _kenya_site_request() and not portal_kenya.document_is_kenya(document):
        return jsonify({"ok": False, "message": "Document not found."}), 404
    return _library_file_response_for_operations(document_id)


def _library_file_response_for_operations(document_id: str) -> Response:
    loaded = document_library.read_document_bytes(document_id)
    if loaded is None:
        return jsonify({"ok": False, "message": "Document not found."}), 404
    document, payload = loaded
    size = len(payload)
    download = (request.args.get("download") or "").strip() in {"1", "true", "yes"}
    filename = document.get("filename") or f"{document_id}.pdf"
    disposition = "attachment" if download else "inline"
    range_header = request.headers.get("Range") or ""
    byte_range = _parse_byte_range(range_header, size) if range_header else None
    if range_header and byte_range is None:
        response = Response(status=416)
        response.headers["Content-Range"] = f"bytes */{size}"
        response.headers["Accept-Ranges"] = "bytes"
        response.headers["Cache-Control"] = "no-store"
        return response
    start, end = byte_range if byte_range else (0, size - 1 if size else 0)
    body = payload[start : end + 1] if size else b""
    response = Response(
        body,
        status=206 if byte_range else 200,
        mimetype=document.get("content_type") or "application/octet-stream",
    )
    response.headers["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Content-Length"] = str(len(body))
    if byte_range:
        response.headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return response


@portal_bp.post("/api/v1/ops-room")
@portal_bp.post("/api/v1/operations-room")
def api_ops_room_ingest() -> Response:
    if not portal_auth.request_has_api_key():
        user = portal_auth.current_user()
        if user is None:
            return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
        if user.get("role") != "admin":
            return jsonify({"ok": False, "message": "Administrator access is required."}), 403
        return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The ingest body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    try:
        stored = portal_ops_room.ingest_content(payload, tenant)
    except portal_ops_room.OpsRoomError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "tenant": tenant, "updated_at": stored.get("updated_at"), "content": stored})


@portal_bp.get("/api/v1/ops-room/governorate-ratings")
@portal_bp.get("/portal/api/admin/governorate-ratings")
def api_governorate_ratings() -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    try:
        payload = {
            "ok": True,
            "tenant": tenant,
            "ratings": portal_ratings.current(tenant),
            "history": portal_ratings.history(tenant, request.args.get("governorate") or ""),
        }
    except portal_ratings.RatingError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.post("/api/v1/ops-room/governorate-ratings")
@portal_bp.put("/api/v1/ops-room/governorate-ratings")
def api_approve_governorate_ratings() -> Response:
    denied = _ops_write_actor()
    if denied:
        return denied
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The rating body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    try:
        stored = portal_ratings.approve(payload, tenant)
    except portal_ratings.RatingError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify(stored)


def _ops_write_actor() -> Response | None:
    if portal_auth.request_has_api_key():
        return None
    user = portal_auth.current_user()
    if user is None:
        return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
    if user.get("role") != "admin":
        return jsonify({"ok": False, "message": "Administrator access is required."}), 403
    return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401


@portal_bp.post("/api/v1/ops-room/flash-alerts")
@portal_bp.put("/api/v1/ops-room/flash-alerts")
def api_ops_room_flash_alerts() -> Response:
    denied = _ops_write_actor()
    if denied:
        return denied
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The flash alert body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    try:
        alerts = portal_ops_home.ingest_flash_alerts(payload, tenant)
    except portal_ops_home.HomeError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "tenant": tenant, "flash_alerts": alerts})


@portal_bp.get("/api/v1/ops-room/flash-alerts")
def api_list_ops_room_flash_alerts() -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    content = portal_ops_room.ensure_seeded(tenant)
    return jsonify({"ok": True, "tenant": tenant, "flash_alerts": content.get("flash_alerts") or []})


@portal_bp.get("/api/v1/ops-room/viewer-clients")
@portal_bp.get("/portal/api/admin/operations/viewer-clients")
def api_list_viewer_clients() -> Response:
    actor, error = _viewer_admin_or_key()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    return jsonify({"ok": True, "tenant": tenant, "mappings": portal_ops_home.list_viewer_mappings(tenant)})


@portal_bp.post("/api/v1/ops-room/viewer-clients")
@portal_bp.put("/api/v1/ops-room/viewer-clients")
@portal_bp.post("/portal/api/admin/operations/viewer-clients")
def api_save_viewer_client() -> Response:
    denied = _ops_write_actor()
    if denied:
        return denied
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The mapping body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    try:
        stored = portal_ops_home.save_viewer_mapping(payload, tenant)
    except portal_ops_home.HomeError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "tenant": tenant, "mapping": stored})


def _viewer_admin_or_key() -> tuple[dict | None, Response | None]:
    if portal_auth.request_has_api_key():
        return {"role": "api", "email": "api", "tenant": "emerald"}, None
    user = portal_auth.current_user()
    if user and user.get("role") == "admin":
        return user, None
    if user:
        return None, (jsonify({"ok": False, "message": "Administrator access is required."}), 403)
    return None, (jsonify({"ok": False, "message": "A portal session or PORTAL_API_KEY is required."}), 401)


def _viewer_list_or_key() -> tuple[dict | None, Response | None]:
    if portal_auth.request_has_api_key():
        return {"role": "api", "email": "api", "tenant": "emerald"}, None
    user = portal_auth.current_user()
    if portal_auth.can_view_admin_backend(user):
        return user, None
    if user:
        return None, (jsonify({"ok": False, "message": "Administrator or viewer access is required."}), 403)
    return None, (jsonify({"ok": False, "message": "A portal session or PORTAL_API_KEY is required."}), 401)


@portal_bp.get("/api/v1/viewers")
@portal_bp.get("/portal/api/admin/viewers")
def api_list_viewers() -> Response:
    actor, error = _viewer_list_or_key()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    return jsonify({"ok": True, "viewers": portal_viewers.list_viewers(tenant)})


@portal_bp.post("/api/v1/viewers")
@portal_bp.post("/portal/api/admin/viewers")
def api_create_viewer() -> Response:
    actor, error = _viewer_admin_or_key()
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    send_email = bool(payload.get("send_email"))
    try:
        created = portal_viewers.create_viewer(
            email=str(payload.get("email") or ""),
            display_name=str(payload.get("display_name") or payload.get("name") or ""),
            tenant=str(payload.get("tenant") or "emerald"),
            send_email=send_email,
            scope=str(payload.get("scope") or payload.get("access") or ""),
        )
    except portal_viewers.ViewerError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify(created), 201


@portal_bp.post("/api/v1/viewers/<user_id>/disable")
@portal_bp.post("/portal/api/admin/viewers/<user_id>/disable")
def api_disable_viewer(user_id: str) -> Response:
    actor, error = _viewer_admin_or_key()
    if error:
        return error
    try:
        viewer = portal_viewers.set_disabled(user_id, True)
    except portal_viewers.ViewerError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "viewer": viewer})


@portal_bp.post("/api/v1/viewers/<user_id>/enable")
@portal_bp.post("/portal/api/admin/viewers/<user_id>/enable")
def api_enable_viewer(user_id: str) -> Response:
    actor, error = _viewer_admin_or_key()
    if error:
        return error
    try:
        viewer = portal_viewers.set_disabled(user_id, False)
    except portal_viewers.ViewerError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "viewer": viewer})


@portal_bp.post("/api/v1/viewers/<user_id>/scope")
@portal_bp.put("/api/v1/viewers/<user_id>/scope")
@portal_bp.post("/portal/api/admin/viewers/<user_id>/scope")
def api_set_viewer_scope(user_id: str) -> Response:
    actor, error = _viewer_admin_or_key()
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    try:
        viewer = portal_viewers.set_scope(user_id, str(payload.get("scope") or payload.get("access") or ""))
    except portal_viewers.ViewerError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "viewer": viewer})


@portal_bp.post("/api/v1/viewers/<user_id>/reset")
@portal_bp.post("/portal/api/admin/viewers/<user_id>/reset")
def api_reset_viewer(user_id: str) -> Response:
    actor, error = _viewer_admin_or_key()
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    try:
        result = portal_viewers.reset_viewer(user_id, send_email=bool(payload.get("send_email")))
    except portal_viewers.ViewerError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify(result)


@portal_bp.get("/portal/api/admin/operations/library")
def api_admin_operations_library() -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    return jsonify({"ok": True, "documents": portal_ops_room.admin_library_flags(tenant)})


@portal_bp.post("/portal/api/admin/operations/library/<document_id>")
@portal_bp.post("/api/v1/ops-room/library/<document_id>")
def api_admin_toggle_operations_document(document_id: str) -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    hidden = payload.get("hidden")
    if hidden is None:
        hidden = not bool(payload.get("shown", True))
    document = document_library.get_document(document_id)
    if document is None:
        return jsonify({"ok": False, "message": "Document not found."}), 404
    tenant = document.get("tenant") or "emerald"
    stored = portal_store.set_library_document_hidden(tenant, document_id, bool(hidden))
    return jsonify({"ok": True, "document": stored})


@portal_bp.get("/portal/reports/<report_id>")
def portal_report_view(report_id: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(request.path)
    report = portal_store.get_report(report_id)
    if report is None:
        abort(404)
    if not portal_auth.user_can_access_tenant(user, report["tenant"]):
        abort(403)
    if not portal_auth.can_view_admin_backend(user) and report.get("status") != "published":
        abort(404)
    return _html("view.html")


def _pdf_response(report_id: str) -> Response:
    user = portal_auth.current_user()
    api_ok = portal_auth.request_has_api_key()
    if user is None and not api_ok:
        abort(401)
    report = portal_store.get_report(report_id)
    if report is None:
        abort(404)
    if user is not None:
        if not portal_auth.user_can_access_tenant(user, report["tenant"]):
            abort(403)
        if not portal_auth.can_view_admin_backend(user) and report.get("status") != "published":
            abort(404)
    payload = portal_store.read_pdf(report_id)
    if not payload:
        abort(404)
    download = (request.args.get("download") or "").strip() in {"1", "true", "yes"}
    filename = report.get("filename") or f"{report_id}.pdf"
    response = Response(payload, mimetype="application/pdf")
    disposition = "attachment" if download else "inline"
    response.headers["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/portal/reports/<report_id>/pdf")
def portal_report_pdf(report_id: str) -> Response:
    return _pdf_response(report_id)


@portal_bp.get("/portal/api/bootstrap")
def portal_bootstrap() -> Response:
    user = portal_auth.current_user()
    host_tenant = _host_tenant()
    tenant_slug = (
        request.args.get("tenant")
        or (user["tenant"] if user and user.get("role") != "admin" else None)
        or (host_tenant["slug"] if host_tenant else None)
        or "emerald"
    )
    tenant = portal_config.get_tenant(tenant_slug) or portal_config.get_tenant("emerald")
    return jsonify(
        {
            "ok": True,
            "user": user,
            "tenant": tenant,
            "tenants": [
                {"slug": item["slug"], "name": item["name"]}
                for item in portal_config.TENANTS.values()
            ],
            "regions": list(portal_config.REGIONS),
            "tiers": list(portal_config.TIERS),
            "host_tenant": host_tenant["slug"] if host_tenant else None,
        }
    )


@portal_bp.get("/portal/api/reports")
@portal_auth.require_login
def portal_api_reports() -> Response:
    user = portal_auth.current_user()
    assert user is not None
    tenant = (request.args.get("tenant") or user.get("tenant") or "emerald").strip().lower()
    if user.get("role") not in {"admin", "viewer"}:
        tenant = user["tenant"]
    if not portal_auth.user_can_access_tenant(user, tenant):
        return jsonify({"ok": False, "message": "This account cannot open that tenant."}), 403
    backend_reader = portal_auth.can_view_admin_backend(user)
    include_unpublished = backend_reader and (request.args.get("status") or "") != "published"
    status = request.args.get("status") or None
    if not backend_reader:
        status = "published"
        include_unpublished = False
    reports = portal_store.list_reports(
        tenant=tenant,
        region=portal_config.normalize_region(request.args.get("region")) if request.args.get("region") else None,
        tier=portal_config.normalize_tier(request.args.get("tier")) if request.args.get("tier") else None,
        status=status if status in portal_config.STATUSES else None,
        query=request.args.get("q"),
        include_unpublished=include_unpublished or user.get("role") == "admin",
    )
    if not portal_auth.can_view_admin_backend(user):
        reports = [item for item in reports if item.get("status") == "published"]
    origin = _request_origin()
    return jsonify({"ok": True, "reports": [portal_service.public_report(item, origin) for item in reports]})


def _api_key_or_admin() -> tuple[dict | None, Response | None]:
    if portal_auth.request_has_api_key():
        return {"role": "api", "email": "api", "tenant": "emerald"}, None
    user = portal_auth.current_user()
    if user and user.get("role") == "admin":
        return user, None
    if user:
        return None, (jsonify({"ok": False, "message": "Administrator access is required."}), 403)
    return None, (jsonify({"ok": False, "message": "A portal session or PORTAL_API_KEY is required."}), 401)


def _api_key_or_admin_or_viewer() -> tuple[dict | None, Response | None]:
    if portal_auth.request_has_api_key():
        return {"role": "api", "email": "api", "tenant": "emerald"}, None
    user = portal_auth.current_user()
    if portal_auth.can_view_admin_backend(user):
        return user, None
    if user:
        return None, (jsonify({"ok": False, "message": "Administrator or viewer access is required."}), 403)
    return None, (jsonify({"ok": False, "message": "A portal session or PORTAL_API_KEY is required."}), 401)


def _admin_dispatch_payload() -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    return jsonify(portal_service.dispatch_dashboard(tenant, _request_origin()))


@portal_bp.get("/portal/api/admin/dispatch")
@portal_bp.get("/admin/api/dispatch")
@portal_bp.get("/api/v1/admin/dispatch")
def admin_dispatch() -> Response:
    return _admin_dispatch_payload()


def _ops_dashboard_payload() -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    user = actor or {}
    tenant = (request.args.get("tenant") or user.get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    started = time.perf_counter()
    dashboard = portal_ops.dashboard_payload(tenant)
    dash_ms = (time.perf_counter() - started) * 1000
    mark = time.perf_counter()
    payload = portal_ops_home.enrich_dashboard(dashboard, tenant)
    if portal_global.enabled():
        payload = portal_global.attach_dashboard(payload, tenant)
    else:
        payload["global_view_enabled"] = False
    enrich_ms = (time.perf_counter() - mark) * 1000
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    total_ms = (time.perf_counter() - started) * 1000
    response.headers["Server-Timing"] = (
        f"dashboard;dur={dash_ms:.1f}, enrich;dur={enrich_ms:.1f}, total;dur={total_ms:.1f}"
    )
    return response


@portal_bp.get("/portal/api/admin/ops")
@portal_bp.get("/admin/api/ops")
def admin_ops_dashboard() -> Response:
    return _ops_dashboard_payload()


@portal_bp.get("/portal/api/admin/global")
@portal_bp.get("/admin/api/global")
def admin_global_dashboard() -> Response:
    if not portal_global.enabled():
        return jsonify({"ok": False, "message": "The global view is not enabled."}), 404
    return _ops_dashboard_payload()


def _records_read_payload() -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    payload = portal_records.display_payload(tenant)
    payload["ok"] = True
    payload["tenant"] = tenant
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


def _records_write_payload() -> Response:
    if not portal_auth.request_has_api_key():
        user = portal_auth.current_user()
        if user is None:
            return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
        if user.get("role") != "admin":
            return jsonify({"ok": False, "message": "Administrator access is required."}), 403
        return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The records body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    try:
        stored = portal_records.replace_records(payload, tenant)
    except portal_records.RecordsError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    display = portal_records.display_payload(tenant)
    return jsonify(
        {
            "ok": True,
            "record_only": True,
            "tenant": tenant,
            "updated_at": stored.get("updated_at"),
            "sent_items": display.get("sent_items") or [],
            "distribution_lists": display.get("distribution_lists") or [],
            "summary": display.get("summary") or {},
        }
    )


@portal_bp.get("/api/v1/portal-records")
@portal_bp.get("/api/v1/records")
@portal_bp.get("/portal/api/admin/records")
@portal_bp.get("/admin/api/records")
def api_get_portal_records() -> Response:
    return _records_read_payload()


@portal_bp.post("/api/v1/portal-records")
@portal_bp.put("/api/v1/portal-records")
@portal_bp.post("/api/v1/records")
@portal_bp.put("/api/v1/records")
def api_replace_portal_records() -> Response:
    return _records_write_payload()


def _library_list_payload() -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    documents = document_library.list_documents(
        tenant,
        region=request.args.get("region"),
        doc_type=request.args.get("doc_type") or request.args.get("type"),
        date_from=request.args.get("from") or request.args.get("date_from") or request.args.get("date"),
        date_to=request.args.get("to") or request.args.get("date_to") or request.args.get("date"),
        query=request.args.get("q"),
        governorate=request.args.get("governorate"),
        include_governorates=(request.args.get("include_governorates") or "").strip() in {"1", "true", "yes"},
        limit=5000,
    )
    payload = document_library.catalogue()
    payload.update({"ok": True, "tenant": tenant, "documents": documents})
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


def _library_metadata_from_request() -> tuple[dict, bytes | None]:
    if request.files:
        upload = request.files.get("file") or request.files.get("document") or request.files.get("pdf")
        file_bytes = upload.read() if upload else None
        meta = {key: request.form.get(key) for key in request.form}
        if upload and not meta.get("filename"):
            meta["filename"] = upload.filename
        return meta, file_bytes
    payload = request.get_json(silent=True) or {}
    file_bytes = None
    raw_b64 = payload.get("file_base64") or payload.get("pdf_base64")
    if raw_b64:
        import base64

        try:
            file_bytes = base64.b64decode(str(raw_b64), validate=False)
        except (ValueError, TypeError):
            file_bytes = b""
    return payload, file_bytes


def _library_direct_upload() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    metadata, file_bytes = _library_metadata_from_request()
    tenant = (metadata.get("tenant") or request.args.get("tenant") or (actor or {}).get("tenant") or "emerald")
    tenant = str(tenant).strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    if file_bytes is None:
        return jsonify({"ok": False, "message": "A document file is required."}), 400
    try:
        parsed = document_library.parse_metadata(metadata, tenant=tenant)
        stored = document_library.store_direct_upload(
            parsed,
            file_bytes,
            created_by=(actor or {}).get("email") or "api",
        )
    except document_library.LibraryError as exc:
        return jsonify({"ok": False, "message": str(exc), "storage_only": True}), exc.status
    status = 200 if stored.get("replaced") else 201
    return jsonify({"ok": True, "storage_only": True, "document": stored, "replaced": stored.get("replaced")}), status


def _parse_byte_range(header: str, size: int) -> tuple[int, int] | None:
    text = (header or "").strip()
    if not text.lower().startswith("bytes=") or size <= 0:
        return None
    spec = text.split("=", 1)[1].split(",", 1)[0].strip()
    if "-" not in spec:
        return None
    start_text, end_text = spec.split("-", 1)
    try:
        if start_text == "":
            length = int(end_text)
            if length <= 0:
                return None
            start = max(0, size - length)
            end = size - 1
        else:
            start = int(start_text)
            end = int(end_text) if end_text else size - 1
    except ValueError:
        return None
    if start < 0 or start >= size:
        return None
    end = min(end, size - 1)
    if end < start:
        return None
    return start, end


def _library_file_response(document_id: str) -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    loaded = document_library.read_document_bytes(document_id)
    if loaded is None:
        return jsonify({"ok": False, "message": "Document not found."}), 404
    document, payload = loaded
    size = len(payload)
    download = (request.args.get("download") or "").strip() in {"1", "true", "yes"}
    filename = document.get("filename") or f"{document_id}.pdf"
    disposition = "attachment" if download else "inline"
    range_header = request.headers.get("Range") or ""
    byte_range = _parse_byte_range(range_header, size) if range_header else None
    if range_header and byte_range is None:
        response = Response(status=416)
        response.headers["Content-Range"] = f"bytes */{size}"
        response.headers["Accept-Ranges"] = "bytes"
        response.headers["Cache-Control"] = "no-store"
        return response
    start, end = byte_range if byte_range else (0, size - 1 if size else 0)
    body = payload[start : end + 1] if size else b""

    def _stream():
        view = memoryview(body)
        offset = 0
        step = 64 * 1024
        while offset < len(view):
            yield view[offset : offset + step].tobytes()
            offset += step

    response = Response(
        stream_with_context(_stream()),
        status=206 if byte_range else 200,
        mimetype=document.get("content_type") or "application/octet-stream",
        direct_passthrough=False,
    )
    response.headers["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Content-Length"] = str(len(body))
    if byte_range:
        response.headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return response


@portal_bp.get("/api/v1/library")
@portal_bp.get("/api/v1/library/documents")
@portal_bp.get("/portal/api/admin/library")
@portal_bp.get("/admin/api/library")
def api_list_library() -> Response:
    return _library_list_payload()


@portal_bp.post("/api/v1/library")
@portal_bp.post("/api/v1/library/documents")
@portal_bp.post("/portal/api/admin/library")
def api_upload_library() -> Response:
    return _library_direct_upload()


@portal_bp.post("/api/v1/library/uploads")
@portal_bp.post("/portal/api/admin/library/uploads")
def api_start_library_upload() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The upload body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or (actor or {}).get("tenant") or "emerald")
    tenant = str(tenant).strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    try:
        metadata = document_library.parse_metadata(payload, tenant=tenant)
        size_bytes = int(payload.get("size_bytes") or 0)
        chunk_count = int(payload.get("chunk_count") or 0)
        started = document_library.start_chunked_upload(metadata, size_bytes=size_bytes, chunk_count=chunk_count)
    except (TypeError, ValueError) as exc:
        if isinstance(exc, document_library.LibraryError):
            return jsonify({"ok": False, "message": str(exc), "storage_only": True}), exc.status
        return jsonify({"ok": False, "message": "size_bytes and chunk_count must be numbers."}), 400
    return jsonify(started), 201


@portal_bp.put("/api/v1/library/uploads/<upload_id>/chunks/<int:index>")
@portal_bp.post("/api/v1/library/uploads/<upload_id>/chunks/<int:index>")
@portal_bp.put("/portal/api/admin/library/uploads/<upload_id>/chunks/<int:index>")
def api_library_upload_chunk(upload_id: str, index: int) -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    payload = request.get_data(cache=False) or b""
    try:
        stored = document_library.store_chunk(upload_id, index, payload)
    except document_library.LibraryError as exc:
        return jsonify({"ok": False, "message": str(exc), "storage_only": True}), exc.status
    return jsonify(stored)


@portal_bp.post("/api/v1/library/uploads/<upload_id>/complete")
@portal_bp.post("/portal/api/admin/library/uploads/<upload_id>/complete")
def api_complete_library_upload(upload_id: str) -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    try:
        stored = document_library.complete_chunked_upload(
            upload_id,
            created_by=(actor or {}).get("email") or "api",
        )
    except document_library.LibraryError as exc:
        return jsonify({"ok": False, "message": str(exc), "storage_only": True}), exc.status
    status = 200 if stored.get("replaced") else 201
    return jsonify({"ok": True, "storage_only": True, "document": stored, "replaced": stored.get("replaced")}), status


@portal_bp.get("/api/v1/library/<document_id>")
@portal_bp.get("/portal/api/admin/library/<document_id>")
def api_get_library_document(document_id: str) -> Response:
    actor, error = _api_key_or_admin_or_viewer()
    if error:
        return error
    if document_id in {"uploads", "documents"}:
        abort(404)
    document = document_library.get_document(document_id)
    if document is None:
        return jsonify({"ok": False, "message": "Document not found."}), 404
    response = jsonify({"ok": True, "storage_only": True, "document": document})
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/api/v1/library/<document_id>/file")
@portal_bp.get("/portal/api/admin/library/<document_id>/file")
@portal_bp.get("/admin/library/<document_id>/file")
def api_library_file(document_id: str) -> Response:
    return _library_file_response(document_id)


@portal_bp.post("/api/v1/ops-snapshot")
@portal_bp.post("/api/v1/ops/snapshot")
def api_ops_snapshot() -> Response:
    if not portal_auth.request_has_api_key():
        user = portal_auth.current_user()
        if user is None:
            return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
        if user.get("role") != "admin":
            return jsonify({"ok": False, "message": "Administrator access is required."}), 403
        return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The ingest body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    try:
        snapshot = portal_ops.ingest_snapshot(payload, tenant)
    except portal_ops.OpsError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify(
        {
            "ok": True,
            "tenant": tenant,
            "updated_at": snapshot.get("updated_at"),
            "updated_areas": snapshot.get("updated_areas") or [],
            "updated_sections": snapshot.get("updated_sections") or [],
            "snapshot": snapshot,
        }
    )


def _metadata_from_request() -> tuple[dict, bytes | None]:
    pdf_bytes = None
    if request.files:
        upload = request.files.get("pdf") or request.files.get("file")
        if upload:
            pdf_bytes = upload.read()
        meta = {key: request.form.get(key) for key in request.form}
        headlines = request.form.getlist("headlines") or request.form.get("headlines")
        if isinstance(headlines, list) and len(headlines) == 1:
            headlines = headlines[0]
        if isinstance(headlines, str):
            try:
                parsed = json.loads(headlines)
                headlines = parsed
            except json.JSONDecodeError:
                headlines = [line.strip() for line in headlines.split("\n") if line.strip()]
        meta["headlines"] = headlines
        if "notify_subscribers" in request.form:
            meta["notify_subscribers"] = request.form.get("notify_subscribers")
        for key in ("kpis", "rating_badges"):
            raw = meta.get(key)
            if isinstance(raw, str) and raw.strip():
                try:
                    meta[key] = json.loads(raw)
                except json.JSONDecodeError:
                    pass
        return meta, pdf_bytes
    payload = request.get_json(silent=True) or {}
    return payload, None


@portal_bp.post("/api/v1/reports")
def api_publish_report() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    metadata, pdf_bytes = _metadata_from_request()
    try:
        report = portal_service.publish_report(
            metadata,
            pdf_bytes=pdf_bytes,
            created_by=(actor or {}).get("email") or "api",
            request_origin=_request_origin(),
        )
    except portal_service.PortalError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "report": report, "report_id": report["id"], "portal_link": report["portal_url"]}), 201


@portal_bp.get("/api/v1/reports")
def api_list_reports() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        # Clients may list their own published reports with a session.
        user = portal_auth.current_user()
        if user is None:
            return error
        tenant = user["tenant"]
        reports = portal_store.list_reports(tenant=tenant, status="published")
        origin = _request_origin()
        return jsonify({"ok": True, "reports": [portal_service.public_report(item, origin) for item in reports]})
    reports = portal_store.list_reports(
        tenant=(request.args.get("tenant") or "").strip().lower() or None,
        region=portal_config.normalize_region(request.args.get("region")) if request.args.get("region") else None,
        tier=portal_config.normalize_tier(request.args.get("tier")) if request.args.get("tier") else None,
        status=request.args.get("status") or None,
        include_unpublished=True,
    )
    origin = _request_origin()
    return jsonify({"ok": True, "reports": [portal_service.public_report(item, origin) for item in reports]})


@portal_bp.post("/api/v1/reports/<report_id>/publish")
def api_publish_existing(report_id: str) -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    notify = payload.get("notify_subscribers")
    if notify is None:
        notify = True
    try:
        report = portal_service.approve_and_publish(
            report_id,
            notify_subscribers=bool(notify),
            request_origin=_request_origin(),
        )
    except portal_service.PortalError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "report": report, "email_delivery_count": report.get("email_delivery_count")})


@portal_bp.post("/api/v1/reports/<report_id>/hold")
def api_hold_existing(report_id: str) -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    try:
        report = portal_service.hold_report(report_id)
    except portal_service.PortalError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "report": report})


@portal_bp.get("/portal/api/admin/overview")
@portal_auth.require_admin_read
def admin_overview() -> Response:
    tenant = (request.args.get("tenant") or "emerald").strip().lower()
    origin = _request_origin()
    reports = portal_store.list_reports(tenant=tenant, include_unpublished=True)
    return jsonify(
        {
            "ok": True,
            "reports": [portal_service.public_report(item, origin) for item in reports],
            "subscribers": portal_store.list_subscribers(tenant),
            "logs": portal_store.list_delivery_logs(tenant),
            "users": portal_store.list_users(tenant),
            "settings": _email_settings_payload(tenant),
        }
    )


def _email_settings_payload(tenant_slug: str) -> dict:
    tenant = portal_config.get_tenant(tenant_slug) or portal_config.get_tenant("emerald") or {}
    stored = portal_store.get_tenant_settings(tenant_slug)
    return {
        "tenant": tenant_slug,
        "bcc_email": stored.get("bcc_email") or "",
        "reply_to_email": stored.get("reply_to_email") or "",
        "effective_bcc_email": portal_config.bcc_email_for(tenant),
        "effective_reply_to_email": portal_config.reply_to_email_for(tenant),
        "from_email": portal_config.from_header_for(tenant),
    }


@portal_bp.post("/portal/api/admin/settings")
@portal_auth.require_admin
def admin_save_settings() -> Response:
    payload = request.get_json(silent=True) or {}
    tenant = (payload.get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    bcc = str(payload.get("bcc_email") or "").strip()
    reply_to = str(payload.get("reply_to_email") or "").strip()
    if bcc and "@" not in bcc:
        return jsonify({"ok": False, "message": "BCC email is not valid."}), 400
    if reply_to and "@" not in reply_to:
        return jsonify({"ok": False, "message": "Reply-To email is not valid."}), 400
    portal_store.save_tenant_settings(tenant, bcc_email=bcc, reply_to_email=reply_to)
    return jsonify({"ok": True, "settings": _email_settings_payload(tenant)})


@portal_bp.post("/portal/api/admin/subscribers")
@portal_auth.require_admin
def admin_save_subscriber() -> Response:
    payload = request.get_json(silent=True) or {}
    tenant = (payload.get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    email = str(payload.get("email") or "").strip().lower()
    if "@" not in email:
        return jsonify({"ok": False, "message": "A valid email is required."}), 400
    regions = [portal_config.normalize_region(item) for item in (payload.get("regions") or [])]
    tiers = [portal_config.normalize_tier(item) for item in (payload.get("tiers") or [])]
    name = payload.get("name")
    item = portal_store.upsert_subscriber(
        tenant=tenant,
        email=email,
        regions=[item for item in regions if item],
        tiers=[item for item in tiers if item],
        active=bool(payload.get("active", True)),
        subscriber_id=payload.get("id"),
        name=None if name is None else str(name),
    )
    return jsonify({"ok": True, "subscriber": item})


@portal_bp.delete("/portal/api/admin/subscribers/<subscriber_id>")
@portal_auth.require_admin
def admin_delete_subscriber(subscriber_id: str) -> Response:
    deleted = portal_store.delete_subscriber(subscriber_id)
    if not deleted:
        return jsonify({"ok": False, "message": "Subscriber not found."}), 404
    return jsonify({"ok": True})


@portal_bp.route("/mcp", methods=["GET", "POST", "DELETE", "OPTIONS"])
@portal_bp.route("/mcp/", methods=["GET", "POST", "DELETE", "OPTIONS"])
def mcp_endpoint() -> Response:
    return portal_mcp.dispatch()


def emerald_root() -> Response | None:
    tenant = _host_tenant()
    if tenant is None:
        return None
    return _library_response(tenant["slug"])
