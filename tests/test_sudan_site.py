"""Standalone Sudan site: shared operations data, scoped access, state pages."""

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
import portal_auth
import portal_ops
import portal_store
import sudan_states

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}


class SudanSiteTests(unittest.TestCase):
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

    def _login(self, email: str, password: str, nxt: str = "/sudan"):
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

    def _upload(self, **overrides):
        meta = {
            "tenant": "emerald",
            "title": "Example Sudan Daily Brief",
            "region": "Sudan",
            "doc_type": "daily",
            "document_date": "2026-12-28",
            "filename": "example-sudan-daily.pdf",
        }
        meta.update(overrides)
        data = dict(meta)
        data["file"] = (io.BytesIO(MINIMAL_PDF), meta["filename"])
        return self.client.post("/api/v1/library", data=data, headers=API_HEADERS)

    def test_eighteen_states_are_catalogued_without_abyei(self):
        self.assertEqual(len(sudan_states.ORDER), 18)
        self.assertEqual(len(sudan_states.GROUPS), 6)
        self.assertEqual(sudan_states.normalize_state("Gezira"), "al-jazirah")
        self.assertEqual(sudan_states.normalize_state("Gedaref"), "al-qadarif")
        self.assertEqual(sudan_states.normalize_state("Abyei"), "")
        self.assertEqual(sum(len(sudan_states.group_ids(group["id"])) for group in sudan_states.GROUPS), 18)
        tiles = Path("static/portal/sudan-states.js").read_text(encoding="utf-8")
        self.assertEqual(tiles.count('"neighbours"'), 18)
        self.assertNotIn("Abyei", tiles)
        source = Path("sudan_states.geojson").read_text(encoding="utf-8")
        self.assertIn("geoBoundaries SDN ADM1 simplified", source)
        self.assertNotIn("Abyei", source)

    def test_republic_of_sudan_alias_redirects(self):
        alias = self.client.get("/republic-of-sudan", follow_redirects=False)
        self.assertEqual(alias.status_code, 302)
        self.assertTrue(alias.headers.get("Location", "").endswith("/sudan"))
        state = self.client.get("/republic-of-sudan/khartoum", follow_redirects=False)
        self.assertEqual(state.status_code, 302)
        self.assertTrue(state.headers.get("Location", "").endswith("/sudan/khartoum"))

    def test_anonymous_sudan_redirects_to_signin(self):
        page = self.client.get("/sudan")
        self.assertEqual(page.status_code, 302)
        self.assertIn("/portal/login", page.headers.get("Location", ""))
        self.assertIn("next=/sudan", page.headers.get("Location", ""))
        signin = self.client.get("/portal/login?next=/sudan")
        html = signin.get_data(as_text=True)
        self.assertIn("Powered by", html)
        self.assertIn("Enter Sudan site", html)
        self.assertEqual(signin.headers.get("X-Robots-Tag"), "noindex, nofollow, noarchive")

    def test_staff_can_open_sudan_and_other_sites_stay_intact(self):
        self._login("dawn@example.test", "admin-test-password", "/operations")
        for path, marker in (
            ("/operations", "emerald-georiskglobal-light.webp"),
            ("/syria", 'data-site="syria"'),
            ("/middle-east", 'data-site="middle-east"'),
            ("/ksa", 'data-site="ksa"'),
            ("/iraq", 'data-site="iraq"'),
        ):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200, path)
            self.assertIn(marker, page.get_data(as_text=True))
        sudan = self.client.get("/sudan")
        self.assertEqual(sudan.status_code, 200)
        html = sudan.get_data(as_text=True)
        self.assertIn('data-site="sudan"', html)
        self.assertIn("Sudan Daily Brief", html)
        self.assertIn("Sudan Country Threat and Risk Assessment", html)
        self.assertIn(">States</h2>", html)
        self.assertIn("/static/portal/sudan-states.js", html)
        self.assertIn('id="sudan-month"', html)
        self.assertIn("Starlink", html)
        self.assertIn("Powered by", html)
        self.assertEqual(sudan.headers.get("X-Robots-Tag"), "noindex, nofollow, noarchive")
        state = self.client.get("/sudan/khartoum")
        self.assertEqual(state.status_code, 200)
        self.assertIn("Back to Sudan", state.get_data(as_text=True))

    def test_missing_sudan_rating_is_not_invented(self):
        self._login("dawn@example.test", "admin-test-password", "/sudan")
        payload = self.client.get("/sudan/api").get_json()
        self.assertEqual({item.get("id") for item in payload.get("areas") or []}, {"sudan"})
        rating = (payload.get("area_data") or {}).get("sudan", {}).get("rating")
        self.assertFalse(rating)
        self.assertEqual(len(payload.get("sudan_states") or []), 18)
        self.assertNotIn("iraq", {item.get("id") for item in payload.get("areas") or []})

    def test_filed_sudan_rating_and_documents_stay_scoped(self):
        room = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps({
                "mode": "replace",
                "areas": {
                    "sudan": {"rating": "HIGH", "summary": "Example Sudan picture."},
                    "iraq": {"rating": "MEDIUM", "summary": "Example Iraq picture."},
                },
            }),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(room.status_code, 200, room.get_data(as_text=True))
        sudan_doc = self._upload().get_json()["document"]["id"]
        khartoum_doc = self._upload(title="Khartoum Daily Brief", region="Khartoum", filename="example-khartoum-daily.pdf").get_json()["document"]["id"]
        iraq_doc = self._upload(title="Example Iraq Daily Brief", region="Iraq", filename="example-iraq-daily.pdf").get_json()["document"]["id"]
        self._login("dawn@example.test", "admin-test-password", "/sudan")
        payload = self.client.get("/sudan/api").get_json()
        self.assertEqual((payload.get("area_data") or {}).get("sudan", {}).get("rating"), "HIGH")
        listing = self.client.get("/sudan/api/library?type=daily&region=Sudan").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(sudan_doc, ids)
        self.assertIn(khartoum_doc, ids)
        self.assertNotIn(iraq_doc, ids)
        state = self.client.get("/sudan/api/library?governorate=khartoum").get_json()
        state_ids = {item["id"] for item in state.get("documents") or []}
        self.assertIn(khartoum_doc, state_ids)
        self.assertNotIn(sudan_doc, state_ids)
        self.assertEqual(self.client.get("/sudan/api/library/" + iraq_doc).status_code, 404)

    def test_sudan_only_viewer_is_refused_elsewhere(self):
        created = self._create_viewer("sudan-viewer@example.test", scope="sudan")
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        self.assertEqual(created.get_json()["viewer"]["scope"], "sudan")
        self._set_password(created.get_json()["set_password_url"])
        signed = self._login("sudan-viewer@example.test", "viewer-test-password", "/operations")
        self.assertTrue(signed.headers.get("Location", "").endswith("/sudan"))
        self.assertEqual(self.client.get("/sudan").status_code, 200)
        self.assertEqual(self.client.get("/sudan/khartoum").status_code, 200)
        for path in ("/operations", "/syria", "/middle-east", "/ksa", "/iraq", "/admin/ops"):
            self.assertEqual(self.client.get(path).status_code, 403, path)

    def test_iraq_only_viewer_cannot_open_sudan(self):
        created = self._create_viewer("iraq-viewer@example.test", scope="iraq").get_json()
        self._set_password(created["set_password_url"])
        self._login("iraq-viewer@example.test", "viewer-test-password", "/iraq")
        self.assertEqual(self.client.get("/sudan").status_code, 403)
        self.assertEqual(self.client.get("/iraq").status_code, 200)
