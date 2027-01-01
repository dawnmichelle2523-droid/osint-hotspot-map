"""Public coming-soon page stays separate from the signed-in portal."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ["DISABLE_BACKGROUND"] = "1"
os.environ["DISABLE_HISTORICAL_SYNC"] = "1"
os.environ["SESSION_SECRET"] = "portal-test-session-secret"
os.environ["PORTAL_API_KEY"] = "portal-test-api-key"
os.environ["PORTAL_ADMIN_EMAIL"] = "dawn@example.test"
os.environ["PORTAL_ADMIN_PASSWORD"] = "admin-test-password"
os.environ["PORTAL_DEMO_EMAIL"] = "client@example.test"
os.environ["PORTAL_DEMO_PASSWORD"] = "client-test-password"
os.environ["PORTAL_STORAGE"] = "local"
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY", "ALLOW_INDEXING"):
    os.environ.pop(_name, None)

import app as app_module
import portal_auth
import portal_store

HOST = {"Host": "emerald-georisk.com"}
FORBIDDEN = (
    "Operations Room",
    "/operations",
    "/syria",
    "/middle-east",
    "/ksa",
    "/iraq",
    "/admin",
)


class PublicSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        portal_store.reset_for_tests(Path(cls._tmpdir.name))
        portal_auth.seed_accounts()
        app_module.app.testing = True
        app_module.app.secret_key = "portal-test-session-secret"
        cls.client = app_module.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def setUp(self):
        portal_store.reset_for_tests(Path(self._tmpdir.name))
        portal_auth.seed_accounts()
        self.client = app_module.app.test_client()

    def test_public_page_is_separate_and_indexable(self):
        page = self.client.get("/", headers=HOST)
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("Emerald Solutions Group - Emerald GeoRiskGlobal Risk Intelligence - Coming soon", html)
        self.assertIn("Risk Intelligence", html)
        self.assertIn("Emerald GeoRiskGlobal", html)
        self.assertIn("Powered by", html)
        self.assertIn("/static/coming-soon/brand/esg-logo-dark.png", html)
        self.assertIn("/static/emerald-georiskglobal-dark-horizontal.png", html)
        self.assertIn("/static/coming-soon/brand/favicon.ico", html)
        self.assertIn("Rollout - Q1 2027", html)
        self.assertIn("behind the scenes", html)
        self.assertIn("/static/coming-soon/world-map.svg", html)
        self.assertIn("Risk intelligence with a real human analyst behind every brief", html)
        self.assertIn("SRMC-qualified", html)
        self.assertIn("does not replace the analyst", html)
        self.assertIn("ISO 31000", html)
        self.assertIn("ISO 31030", html)
        self.assertIn("Staff and client sign-in", html)
        self.assertIn("Register interest", html)
        self.assertIn("About", html)
        self.assertIn("Services", html)
        self.assertIn("Geopolitical", html)
        self.assertIn("Contact", html)
        self.assertIn("Journey management", html)
        self.assertIn("Crisis management", html)
        self.assertIn("Flash Reports", html)
        self.assertIn("The Week Ahead", html)
        self.assertIn("seven-day outlook", html)
        self.assertNotIn("forecast", html.lower())
        self.assertIn("every rating change explained", html)
        self.assertIn("Starlink and connectivity awareness", html)
        self.assertIn("two independent sources", html)
        self.assertIn("All 14 governorates", html)
        self.assertIn("Kurdistan Region", html)
        self.assertIn("Strait of Hormuz", html)
        self.assertIn("Arabian Gulf maritime posture", html)
        self.assertIn("More African countries coming", html)
        self.assertIn("#00B050", html)
        self.assertIn("#FFC000", html)
        self.assertIn("#FF0000", html)
        self.assertIn("#000000", html)
        self.assertNotIn("live rating", html.lower())
        self.assertIn("Full Geopolitical News Reports are for signed-in staff and clients.", html)
        self.assertIn("Platform preview", html)
        self.assertIn("Illustrative preview", html)
        self.assertIn("Incidents - 24h", html)
        self.assertIn("Journeys tracked", html)
        self.assertIn("preview-graph", html)
        self.assertIn("/static/coming-soon/coverage-map.svg", html)
        self.assertNotIn("It does not open them", html)
        self.assertGreaterEqual(html.count("health-ring"), 6)
        self.assertIn("pulse-ring", html)
        self.assertIn("step-ring", html)
        self.assertIn("riskdesk@emerald-georisk.com", html)
        self.assertIn('content="index, follow"', html)
        self.assertIn("og:image", html)
        self.assertNotIn("noindex", html)
        self.assertNotIn("X-Robots-Tag", page.headers)
        for phrase in FORBIDDEN:
            self.assertNotIn(phrase, html)
        self.assertNotIn("portal navigation", html.lower())

    def test_robots_and_sitemap_name_only_the_public_page(self):
        robots = self.client.get("/robots.txt", headers=HOST)
        self.assertEqual(robots.status_code, 200)
        text = robots.get_data(as_text=True)
        self.assertIn("Allow: /$", text)
        self.assertIn("Sitemap: https://emerald-georisk.com/sitemap.xml", text)
        sitemap = self.client.get("/sitemap.xml", headers=HOST)
        self.assertEqual(sitemap.status_code, 200)
        body = sitemap.get_data(as_text=True)
        self.assertIn("https://emerald-georisk.com/", body)
        for phrase in ("operations", "syria", "middle-east", "ksa", "iraq", "admin", "Operations"):
            self.assertNotIn(phrase, text)
            self.assertNotIn(phrase, body)

    def test_signed_in_pages_stay_locked_and_noindex(self):
        for path in ("/operations", "/syria", "/middle-east", "/ksa", "/iraq", "/admin/ops"):
            page = self.client.get(path, headers=HOST, follow_redirects=False)
            self.assertEqual(page.status_code, 302, path)
            self.assertIn("/portal/login", page.headers.get("Location", ""))
        login = self.client.get("/portal/login", headers=HOST)
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.headers.get("X-Robots-Tag"), "noindex, nofollow, noarchive")
        self.assertIn('name="robots"', login.get_data(as_text=True))

    def test_signed_in_user_sees_operations_bridge(self):
        signed = self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/"},
            headers=HOST,
            follow_redirects=False,
        )
        self.assertEqual(signed.status_code, 302)
        page = self.client.get("/", headers=HOST)
        html = page.get_data(as_text=True)
        self.assertIn("Go to the Operations Room", html)
        self.assertIn('href="/operations"', html)
        self.assertNotIn("Staff and client sign-in", html)
        operations = self.client.get("/operations", headers=HOST)
        self.assertEqual(operations.status_code, 200)
        self.assertEqual(operations.headers.get("X-Robots-Tag"), "noindex, nofollow, noarchive")

    def test_public_assets_load(self):
        css = self.client.get("/static/coming-soon/public.css", headers=HOST)
        self.assertEqual(css.status_code, 200)
        coverage = self.client.get("/static/coming-soon/coverage-map.svg", headers=HOST)
        self.assertEqual(coverage.status_code, 200)
        self.assertIn(b"<svg", coverage.data)
        coverage.close()
        world = self.client.get("/static/coming-soon/world-map.svg", headers=HOST)
        self.assertEqual(world.status_code, 200)
        self.assertIn(b"<svg", world.data)
        world.close()
        script = self.client.get("/static/coming-soon/public.js", headers=HOST)
        self.assertEqual(script.status_code, 200)
        image = self.client.get("/static/coming-soon/share.png", headers=HOST)
        self.assertEqual(image.status_code, 200)
        headlines = self.client.get("/public/geopolitical-headlines?region=Global", headers=HOST)
        self.assertEqual(headlines.status_code, 200)
        payload = headlines.get_json()
        self.assertTrue(payload["ok"])
        self.assertLessEqual(len(payload["items"]), 6)
        for item in payload["items"]:
            self.assertTrue(item["title"])
            self.assertTrue(item["url"].startswith("http"))
            self.assertNotIn("lat", item)
        hidden = self.client.get("/public/geopolitical-headlines")
        self.assertEqual(hidden.status_code, 404)
        css.close()
        script.close()
        image.close()
