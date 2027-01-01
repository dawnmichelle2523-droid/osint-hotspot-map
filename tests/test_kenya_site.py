"""Standalone Kenya site: shared operations data, scoped access, county pages."""

from __future__ import annotations

import io
import json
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
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY"):
    os.environ.pop(_name, None)

import app as app_module
import kenya_counties
import portal_auth
import portal_ops
import portal_store

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}
FICTIONAL_ROOM = {
    "mode": "replace",
    "as_of": "2026-12-28T08:00:00Z",
    "callout": "Example callout for the Kenya site.",
    "areas": {
        "kenya": {"rating": "HIGH", "summary": "Example Kenya picture."},
        "iraq": {"rating": "MEDIUM", "summary": "Example Iraq picture."},
        "syria": {"rating": "HIGH", "summary": "Example Syria picture."},
    },
}
FICTIONAL_CLIENTS = {
    "clients": [
        {"name": "Rift Logistics", "entity": "Example Entity", "areas": ["Kenya"]},
        {"name": "Harbour Energy", "entity": "Example Entity", "areas": ["Iraq"]},
    ]
}


class KenyaSiteTests(unittest.TestCase):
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
        portal_ops.clear_live_cache()
        self.client = app_module.app.test_client()

    def _login(self, email: str, password: str, nxt: str = "/kenya"):
        return self.client.post(
            "/portal/login",
            data={"email": email, "password": password, "tenant": "emerald", "next": nxt},
            follow_redirects=False,
        )

    def _create_viewer(self, email: str, scope: str = ""):
        payload = {"email": email, "display_name": "Example viewer", "send_email": False}
        if scope:
            payload["scope"] = scope
        return self.client.post(
            "/api/v1/viewers",
            data=json.dumps(payload),
            content_type="application/json",
            headers=API_HEADERS,
        )

    def _set_password(self, url: str, password: str = "viewer-test-password"):
        token = url.split("token=", 1)[1]
        opened = self.client.get("/portal/reset-password?token=" + token, follow_redirects=False)
        self.assertEqual(opened.status_code, 302)
        page = self.client.get("/portal/reset-password")
        html = page.get_data(as_text=True)
        marker = 'name="csrf_token" value="'
        start = html.index(marker) + len(marker)
        csrf = html[start : html.index('"', start)]
        return self.client.post(
            "/portal/reset-password",
            data={"password": password, "confirm": password, "csrf_token": csrf},
            follow_redirects=False,
        )

    def _load_room(self):
        room = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(FICTIONAL_ROOM),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(room.status_code, 200, room.get_data(as_text=True))
        clients = self.client.post(
            "/api/v1/ops-room/clients",
            data=json.dumps(FICTIONAL_CLIENTS),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(clients.status_code, 200, clients.get_data(as_text=True))

    def _upload(self, **overrides):
        meta = {
            "tenant": "emerald",
            "title": "Example Kenya Daily Brief",
            "region": "Kenya",
            "doc_type": "daily",
            "document_date": "2026-12-28",
            "filename": "example-kenya-daily.pdf",
        }
        meta.update(overrides)
        data = dict(meta)
        data["file"] = (io.BytesIO(MINIMAL_PDF), meta["filename"])
        return self.client.post("/api/v1/library", data=data, headers=API_HEADERS)

    def test_forty_seven_counties_are_catalogued(self):
        self.assertEqual(len(kenya_counties.ORDER), 47)
        self.assertEqual(len(kenya_counties.GROUPS), 8)
        self.assertEqual(kenya_counties.normalize_county("Tharaka"), "tharaka-nithi")
        self.assertEqual(kenya_counties.normalize_county("Murang'a"), "muranga")
        self.assertEqual(sum(len(kenya_counties.group_ids(group["id"])) for group in kenya_counties.GROUPS), 47)
        tiles = Path("static/portal/kenya-counties.js").read_text(encoding="utf-8")
        self.assertEqual(tiles.count('"neighbours"'), 47)
        self.assertEqual(tiles.count('"view"'), 47)
        source = Path("kenya_counties.geojson").read_text(encoding="utf-8")
        self.assertIn("geoBoundaries KEN ADM1 simplified", source)

    def test_republic_of_kenya_alias_redirects(self):
        alias = self.client.get("/republic-of-kenya", follow_redirects=False)
        self.assertEqual(alias.status_code, 302)
        self.assertTrue(alias.headers.get("Location", "").endswith("/kenya"))
        county = self.client.get("/republic-of-kenya/nairobi", follow_redirects=False)
        self.assertEqual(county.status_code, 302)
        self.assertTrue(county.headers.get("Location", "").endswith("/kenya/nairobi"))

    def test_anonymous_kenya_redirects_to_signin(self):
        page = self.client.get("/kenya")
        self.assertEqual(page.status_code, 302)
        self.assertIn("/portal/login", page.headers.get("Location", ""))
        self.assertIn("next=/kenya", page.headers.get("Location", ""))
        signin = self.client.get("/portal/login?next=/kenya")
        html = signin.get_data(as_text=True)
        self.assertIn("Powered by", html)
        self.assertIn("Enter Kenya site", html)
        self.assertEqual(signin.headers.get("X-Robots-Tag"), "noindex, nofollow, noarchive")

    def test_staff_can_open_kenya_and_other_sites_stay_intact(self):
        self._login("dawn@example.test", "admin-test-password", "/operations")
        for path, marker in (
            ("/operations", "emerald-georiskglobal-light.webp"),
            ("/syria", 'data-site="syria"'),
            ("/middle-east", 'data-site="middle-east"'),
            ("/ksa", 'data-site="ksa"'),
            ("/iraq", 'data-site="iraq"'),
            ("/sudan", 'data-site="sudan"'),
        ):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200, path)
            self.assertIn(marker, page.get_data(as_text=True))
        kenya = self.client.get("/kenya")
        self.assertEqual(kenya.status_code, 200)
        html = kenya.get_data(as_text=True)
        self.assertIn('data-site="kenya"', html)
        self.assertIn("Kenya Daily Brief", html)
        self.assertIn("Kenya Country Threat and Risk Assessment", html)
        self.assertIn(">Counties</h2>", html)
        self.assertIn("/static/portal/kenya-counties.js", html)
        self.assertIn('id="kenya-month"', html)
        self.assertIn("Starlink", html)
        self.assertIn("Powered by", html)
        self.assertEqual(kenya.headers.get("X-Robots-Tag"), "noindex, nofollow, noarchive")
        county = self.client.get("/kenya/nairobi")
        self.assertEqual(county.status_code, 200)
        self.assertIn("Back to Kenya", county.get_data(as_text=True))

    def test_kenya_payload_hides_other_countries_and_keeps_the_filed_rating(self):
        self._load_room()
        kenya_doc = self._upload().get_json()["document"]["id"]
        nairobi_doc = self._upload(title="Nairobi Daily Brief", region="Nairobi", filename="example-nairobi-daily.pdf").get_json()["document"]["id"]
        iraq_doc = self._upload(title="Example Iraq Daily Brief", region="Iraq", filename="example-iraq-daily.pdf").get_json()["document"]["id"]
        self._login("dawn@example.test", "admin-test-password", "/kenya")
        payload = self.client.get("/kenya/api").get_json()
        self.assertEqual({item.get("id") for item in payload.get("areas") or []}, {"kenya"})
        self.assertEqual((payload.get("area_data") or {}).get("kenya", {}).get("rating"), "HIGH")
        self.assertEqual(len(payload.get("kenya_counties") or []), 47)
        listing = self.client.get("/kenya/api/library?type=daily&region=Kenya").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(kenya_doc, ids)
        self.assertIn(nairobi_doc, ids)
        self.assertNotIn(iraq_doc, ids)
        county = self.client.get("/kenya/api/library?governorate=nairobi").get_json()
        county_ids = {item["id"] for item in county.get("documents") or []}
        self.assertIn(nairobi_doc, county_ids)
        self.assertNotIn(kenya_doc, county_ids)
        self.assertEqual(self.client.get("/kenya/api/library/" + iraq_doc).status_code, 404)

    def test_kenya_only_viewer_is_refused_elsewhere(self):
        created = self._create_viewer("kenya-viewer@example.test", scope="kenya")
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        self.assertEqual(created.get_json()["viewer"]["scope"], "kenya")
        self._set_password(created.get_json()["set_password_url"])
        signed = self._login("kenya-viewer@example.test", "viewer-test-password", "/operations")
        self.assertTrue(signed.headers.get("Location", "").endswith("/kenya"))
        self.assertEqual(self.client.get("/kenya").status_code, 200)
        self.assertEqual(self.client.get("/kenya/mombasa").status_code, 200)
        for path in ("/operations", "/syria", "/middle-east", "/ksa", "/iraq", "/sudan", "/admin/ops"):
            self.assertEqual(self.client.get(path).status_code, 403, path)

    def test_other_site_viewers_cannot_open_kenya(self):
        created = self._create_viewer("iraq-viewer@example.test", scope="iraq").get_json()
        self._set_password(created["set_password_url"])
        self._login("iraq-viewer@example.test", "viewer-test-password", "/iraq")
        self.assertEqual(self.client.get("/kenya").status_code, 403)
        self.assertEqual(self.client.get("/iraq").status_code, 200)
        self.client = app_module.app.test_client()
        sudan = self._create_viewer("sudan-viewer@example.test", scope="sudan").get_json()
        self._set_password(sudan["set_password_url"])
        self._login("sudan-viewer@example.test", "viewer-test-password", "/sudan")
        self.assertEqual(self.client.get("/kenya").status_code, 403)
        self.assertEqual(self.client.get("/sudan").status_code, 200)
