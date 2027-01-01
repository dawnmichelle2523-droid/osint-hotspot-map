"""Standalone Saudi Arabia site: shared operations data, scoped access, region pages."""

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
import saudi_regions

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}
FICTIONAL_ROOM = {
    "mode": "replace",
    "as_of": "2026-12-28T08:00:00Z",
    "callout": "Example callout for the Saudi Arabia site.",
    "areas": {
        "saudi": {"rating": "MEDIUM", "summary": "Example Saudi Arabia picture."},
        "syria": {"rating": "HIGH", "summary": "Example Syria picture."},
        "iraq": {"rating": "MEDIUM", "summary": "Example Iraq picture."},
    },
}
FICTIONAL_CLIENTS = {
    "clients": [
        {"name": "Northwind Logistics", "entity": "Example Entity", "areas": ["Saudi Arabia"]},
        {"name": "Harbour Energy", "entity": "Example Entity", "areas": ["Iraq"]},
    ]
}


class KsaSiteTests(unittest.TestCase):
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

    def _login(self, email: str, password: str, nxt: str = "/ksa"):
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

    def _ready_viewer(self, email: str, scope: str = "") -> None:
        created = self._create_viewer(email, scope=scope).get_json()
        self._set_password(created["set_password_url"])
        signed = self._login(email, "viewer-test-password", "/ksa" if scope == "ksa" else "/operations")
        self.assertEqual(signed.status_code, 302)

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
            "title": "Example Saudi Arabia Daily Brief",
            "region": "Saudi Arabia",
            "doc_type": "daily",
            "document_date": "2026-12-28",
            "filename": "example-saudi-daily.pdf",
        }
        meta.update(overrides)
        data = dict(meta)
        data["file"] = (io.BytesIO(MINIMAL_PDF), meta["filename"])
        return self.client.post("/api/v1/library", data=data, headers=API_HEADERS)

    def test_thirteen_regions_are_catalogued(self):
        self.assertEqual(len(saudi_regions.ORDER), 13)
        self.assertEqual(saudi_regions.normalize_region("Eastern Region"), "eastern-province")
        self.assertEqual(saudi_regions.normalize_region("Mecca"), "makkah")
        tiles = Path("static/portal/saudi-regions.js").read_text(encoding="utf-8")
        self.assertEqual(tiles.count('"neighbours"'), 13)
        self.assertEqual(tiles.count('"view"'), 13)
        syria = Path("static/portal/syria-governorates.js").read_text(encoding="utf-8")
        self.assertNotIn('"neighbours"', syria)
        ui = Path("static/portal/governorates-ui.js").read_text(encoding="utf-8")
        self.assertIn('if (!item || !item.view)', ui)
        self.assertIn('stroke-width="2.2"', ui)

    def test_saudi_arabia_alias_redirects_to_ksa(self):
        alias = self.client.get("/saudi-arabia", follow_redirects=False)
        self.assertEqual(alias.status_code, 302)
        self.assertTrue(alias.headers.get("Location", "").endswith("/ksa"))
        region = self.client.get("/saudi-arabia/riyadh", follow_redirects=False)
        self.assertEqual(region.status_code, 302)
        self.assertTrue(region.headers.get("Location", "").endswith("/ksa/riyadh"))

    def test_anonymous_ksa_redirects_to_signin_and_returns(self):
        page = self.client.get("/ksa")
        self.assertEqual(page.status_code, 302)
        location = page.headers.get("Location", "")
        self.assertIn("/portal/login", location)
        self.assertIn("next=/ksa", location)
        signin = self.client.get("/portal/login?next=/ksa")
        html = signin.get_data(as_text=True)
        self.assertIn("esg-logo-light.png", html)
        self.assertIn("Powered by", html)
        self.assertIn("Emerald GeoRiskGlobal", html)
        signed = self._login("dawn@example.test", "admin-test-password", "/ksa")
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/ksa"))

    def test_staff_can_open_ksa_and_other_sites_stay_intact(self):
        self._login("dawn@example.test", "admin-test-password", "/operations")
        operations = self.client.get("/operations")
        self.assertEqual(operations.status_code, 200)
        ops_html = operations.get_data(as_text=True)
        self.assertIn("/static/portal/brand/emerald-georiskglobal-light.webp", ops_html)
        self.assertNotIn("ksa-powered-by", ops_html)
        syria = self.client.get("/syria")
        self.assertEqual(syria.status_code, 200)
        self.assertIn('data-site="syria"', syria.get_data(as_text=True))
        middle_east = self.client.get("/middle-east")
        self.assertEqual(middle_east.status_code, 200)
        self.assertIn('data-site="middle-east"', middle_east.get_data(as_text=True))
        ksa = self.client.get("/ksa")
        self.assertEqual(ksa.status_code, 200)
        html = ksa.get_data(as_text=True)
        self.assertIn('data-site="ksa"', html)
        self.assertIn("/static/portal/brand/middle-east/esg-logo-light.png", html)
        self.assertIn("ksa-header-powered-by", html)
        self.assertIn("Powered by", html)
        self.assertIn("/static/emerald-georiskglobal-light-horizontal.png", html)
        self.assertIn("Saudi Arabia Daily Brief", html)
        self.assertIn("Saudi Arabia Country Threat and Risk Assessment", html)
        self.assertIn("Regions", html)
        self.assertIn("/static/portal/saudi-regions.js", html)
        self.assertIn('id="ksa-month"', html)
        self.assertNotIn("Month:", html)
        region = self.client.get("/ksa/riyadh")
        self.assertEqual(region.status_code, 200)
        region_html = region.get_data(as_text=True)
        self.assertIn("Back to Saudi Arabia", region_html)
        self.assertNotIn("Back to Syria", region_html)
        admin = self.client.get("/admin/ops")
        self.assertEqual(admin.status_code, 200)

    def test_ksa_payload_uses_shared_ops_room_data_and_hides_other_countries(self):
        self._load_room()
        saudi_doc = self._upload().get_json()["document"]["id"]
        riyadh_doc = self._upload(
            title="Riyadh Daily Brief",
            region="Riyadh",
            filename="example-riyadh-daily.pdf",
        ).get_json()["document"]["id"]
        iraq_doc = self._upload(
            title="Example Iraq Daily Brief",
            region="Iraq",
            filename="example-iraq-daily.pdf",
        ).get_json()["document"]["id"]
        self._login("dawn@example.test", "admin-test-password", "/ksa")
        payload = self.client.get("/ksa/api").get_json()
        self.assertTrue(payload["ok"])
        area_ids = {item.get("id") for item in payload.get("areas") or []}
        self.assertEqual(area_ids, {"saudi"})
        self.assertNotIn("iraq", payload.get("area_data") or {})
        self.assertNotIn("syria", payload.get("area_data") or {})
        self.assertEqual((payload.get("area_data") or {}).get("saudi", {}).get("rating"), "MEDIUM")
        self.assertEqual(len(payload.get("saudi_regions") or []), 13)
        listing = self.client.get("/ksa/api/library?type=daily&region=Saudi Arabia").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(saudi_doc, ids)
        self.assertIn(riyadh_doc, ids)
        self.assertNotIn(iraq_doc, ids)
        region_listing = self.client.get("/ksa/api/library?governorate=riyadh").get_json()
        region_ids = {item["id"] for item in region_listing.get("documents") or []}
        self.assertIn(riyadh_doc, region_ids)
        self.assertNotIn(saudi_doc, region_ids)
        opened = self.client.get("/ksa/api/library/" + iraq_doc)
        self.assertEqual(opened.status_code, 404)
        file_denied = self.client.get("/ksa/api/library/" + iraq_doc + "/file")
        self.assertEqual(file_denied.status_code, 404)
        operations = self.client.get("/portal/api/operations").get_json()
        ops_ids = {item.get("id") for item in operations.get("areas") or []}
        self.assertIn("iraq", ops_ids)
        self.assertIn("syria", ops_ids)

    def test_ksa_only_viewer_is_allowed_ksa_and_refused_elsewhere(self):
        created = self._create_viewer("ksa-viewer@example.test", scope="ksa")
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        self.assertEqual(created.get_json()["viewer"]["scope"], "ksa")
        self._set_password(created.get_json()["set_password_url"])
        signed = self._login("ksa-viewer@example.test", "viewer-test-password", "/operations")
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/ksa"))
        self.assertEqual(self.client.get("/ksa").status_code, 200)
        self.assertEqual(self.client.get("/ksa/tra").status_code, 200)
        self.assertEqual(self.client.get("/ksa/riyadh").status_code, 200)
        self.assertEqual(self.client.get("/ksa/api").status_code, 200)
        self.assertEqual(self.client.get("/operations").status_code, 403)
        self.assertEqual(self.client.get("/syria").status_code, 403)
        self.assertEqual(self.client.get("/middle-east").status_code, 403)
        self.assertEqual(self.client.get("/portal/api/operations").status_code, 403)
        self.assertEqual(self.client.get("/admin/ops").status_code, 403)
        iraq_doc = self._upload(title="Example Iraq Daily Brief", region="Iraq", filename="example-iraq-daily.pdf")
        document_id = iraq_doc.get_json()["document"]["id"]
        self.assertEqual(self.client.get("/ksa/api/library/" + document_id).status_code, 404)

    def test_syria_and_middle_east_viewers_cannot_open_ksa(self):
        self._ready_viewer("syria-viewer@example.test", scope="syria")
        self.assertEqual(self.client.get("/ksa").status_code, 403)
        self.assertEqual(self.client.get("/syria").status_code, 200)
        self.client = app_module.app.test_client()
        self._ready_viewer("me-viewer@example.test", scope="me")
        self.assertEqual(self.client.get("/ksa").status_code, 403)
        self.assertEqual(self.client.get("/middle-east").status_code, 200)

    def test_full_viewer_gets_ksa_automatically(self):
        self._ready_viewer("full-viewer@example.test")
        self.assertEqual(self.client.get("/ksa").status_code, 200)
        self.assertEqual(self.client.get("/operations").status_code, 200)

    def test_client_account_cannot_open_ksa(self):
        self._login("client@example.test", "client-test-password", "/portal/emerald")
        self.assertEqual(self.client.get("/ksa").status_code, 403)
        self.assertEqual(self.client.get("/ksa/api").status_code, 403)

    def test_non_saudi_client_cannot_open_ksa_site(self):
        self._load_room()
        created = self._create_viewer("iraq-client@example.test").get_json()
        mapped = self.client.post(
            "/api/v1/ops-room/viewer-clients",
            data=json.dumps({"email": "iraq-client@example.test", "client_slug": "harbour-energy"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(mapped.status_code, 200, mapped.get_data(as_text=True))
        self._set_password(created["set_password_url"])
        self._login("iraq-client@example.test", "viewer-test-password", "/operations")
        self.assertEqual(self.client.get("/operations").status_code, 200)
        self.assertEqual(self.client.get("/ksa").status_code, 403)
        self.assertEqual(self.client.get("/ksa/api").status_code, 403)

    def test_saudi_client_sees_only_own_documents(self):
        self._load_room()
        own = self._upload(client="Northwind Logistics", title="Example client Saudi brief", filename="example-client-saudi.pdf")
        other = self._upload(client="Harbour Energy", title="Example other client brief", filename="example-other-client.pdf")
        general = self._upload(title="Example general Saudi brief", filename="example-general-saudi.pdf")
        own_id = own.get_json()["document"]["id"]
        other_id = other.get_json()["document"]["id"]
        general_id = general.get_json()["document"]["id"]
        created = self._create_viewer("ksa-client@example.test", scope="ksa").get_json()
        mapped = self.client.post(
            "/api/v1/ops-room/viewer-clients",
            data=json.dumps({"email": "ksa-client@example.test", "client_slug": "northwind-logistics"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(mapped.status_code, 200, mapped.get_data(as_text=True))
        self._set_password(created["set_password_url"])
        self._login("ksa-client@example.test", "viewer-test-password", "/ksa")
        listing = self.client.get("/ksa/api/library").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(own_id, ids)
        self.assertIn(general_id, ids)
        self.assertNotIn(other_id, ids)
        self.assertEqual(self.client.get("/ksa/api/library/" + other_id).status_code, 404)
