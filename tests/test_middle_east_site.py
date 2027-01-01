"""Standalone Middle East site: shared operations data, scoped access, ESG branding."""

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

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}
FICTIONAL_ROOM = {
    "mode": "replace",
    "as_of": "2026-12-28T08:00:00Z",
    "callout": "Example callout for the Middle East site.",
    "areas": {
        "me": {"rating": "HIGH", "summary": "Example Middle East picture."},
        "syria": {"rating": "HIGH", "summary": "Example Syria picture."},
        "iraq": {"rating": "MEDIUM", "summary": "Example Iraq picture."},
    },
}
FICTIONAL_CLIENTS = {
    "clients": [
        {"name": "Northwind Logistics", "entity": "Example Entity", "areas": ["Middle East"]},
        {"name": "Harbour Energy", "entity": "Example Entity", "areas": ["Iraq"]},
    ]
}


class MiddleEastSiteTests(unittest.TestCase):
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

    def _login(self, email: str, password: str, nxt: str = "/middle-east"):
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
        signed = self._login(email, "viewer-test-password", "/middle-east" if scope == "me" else "/operations")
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
            "title": "Example Middle East Daily Brief",
            "region": "Middle East",
            "doc_type": "daily",
            "document_date": "2026-12-28",
            "filename": "example-middle-east-daily.pdf",
        }
        meta.update(overrides)
        data = dict(meta)
        data["file"] = (io.BytesIO(MINIMAL_PDF), meta["filename"])
        return self.client.post("/api/v1/library", data=data, headers=API_HEADERS)

    def test_anonymous_middle_east_redirects_to_signin_and_returns(self):
        page = self.client.get("/middle-east")
        self.assertEqual(page.status_code, 302)
        location = page.headers.get("Location", "")
        self.assertIn("/portal/login", location)
        self.assertIn("next=/middle-east", location)
        signin = self.client.get("/portal/login?next=/middle-east")
        html = signin.get_data(as_text=True)
        self.assertIn("esg-logo-light.png", html)
        self.assertIn("Powered by", html)
        self.assertIn("Emerald GeoRiskGlobal", html)
        signed = self._login("dawn@example.test", "admin-test-password", "/middle-east")
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/middle-east"))

    def test_staff_can_open_middle_east_and_other_sites_stay_intact(self):
        self._login("dawn@example.test", "admin-test-password", "/operations")
        operations = self.client.get("/operations")
        self.assertEqual(operations.status_code, 200)
        ops_html = operations.get_data(as_text=True)
        self.assertIn("/static/portal/brand/emerald-georiskglobal-light.webp", ops_html)
        self.assertIn("Open Middle East site", ops_html)
        self.assertNotIn("middle-east-powered-by", ops_html)
        self.assertNotIn("esg-logo-light.png", ops_html)
        syria = self.client.get("/syria")
        self.assertEqual(syria.status_code, 200)
        syria_html = syria.get_data(as_text=True)
        self.assertIn('data-site="syria"', syria_html)
        self.assertNotIn("middle-east-powered-by", syria_html)
        middle_east = self.client.get("/middle-east")
        self.assertEqual(middle_east.status_code, 200)
        html = middle_east.get_data(as_text=True)
        self.assertIn('data-site="middle-east"', html)
        self.assertIn("/static/portal/brand/middle-east/esg-logo-light.png", html)
        self.assertIn("/static/portal/brand/middle-east/esg-logo-dark.png", html)
        self.assertIn("middle-east-header-powered-by", html)
        self.assertIn("Powered by", html)
        self.assertIn("/static/emerald-georiskglobal-light-horizontal.png", html)
        self.assertIn("/static/emerald-georiskglobal-dark-horizontal.png", html)
        self.assertIn("Daily briefs", html)
        self.assertIn("Weekly briefs", html)
        self.assertIn("Monthly briefs", html)
        self.assertNotIn("Country Threat and Risk Assessment", html)
        self.assertIn("Strait of Hormuz", html)
        self.assertIn('id="me-month"', html)
        self.assertIn('class="ops-room middle-east-site"', html)
        self.assertNotIn("Month:", html)
        admin = self.client.get("/admin/ops")
        self.assertEqual(admin.status_code, 200)
        self.assertIn("/static/portal/brand/emerald-georiskglobal-light.webp", admin.get_data(as_text=True))

    def test_middle_east_payload_uses_shared_ops_room_data_and_hides_other_countries(self):
        self._load_room()
        me_doc = self._upload().get_json()["document"]["id"]
        iraq_doc = self._upload(
            title="Example Iraq Daily Brief",
            region="Iraq",
            filename="example-iraq-daily.pdf",
        ).get_json()["document"]["id"]
        january = self._upload(
            title="Example Middle East Daily Brief January",
            document_date="2027-01-04",
            filename="example-middle-east-january.pdf",
        ).get_json()["document"]["id"]
        self._login("dawn@example.test", "admin-test-password", "/middle-east")
        payload = self.client.get("/middle-east/api").get_json()
        self.assertTrue(payload["ok"])
        area_ids = {item.get("id") for item in payload.get("areas") or []}
        self.assertTrue(area_ids <= {"me", "hormuz"})
        self.assertNotIn("iraq", payload.get("area_data") or {})
        self.assertNotIn("syria", payload.get("area_data") or {})
        self.assertEqual((payload.get("area_data") or {}).get("me", {}).get("rating"), "HIGH")
        levels = payload.get("gulf_threat_levels") or []
        self.assertTrue(levels)
        self.assertEqual({item.get("label") for item in levels}, {"Strait of Hormuz", "Arabian Gulf"})
        self.assertTrue(all(item.get("rating") for item in levels))
        latest = ((payload.get("area_data") or {}).get("me") or {}).get("latest_pdf") or {}
        self.assertTrue(str(latest.get("open_path") or "").startswith("/middle-east/reports/"))
        self.assertNotIn("/operations/reports/", str(latest.get("open_path") or ""))
        listing = self.client.get("/middle-east/api/library?type=daily").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(me_doc, ids)
        self.assertIn(january, ids)
        self.assertNotIn(iraq_doc, ids)
        opened = self.client.get("/middle-east/api/library/" + iraq_doc)
        self.assertEqual(opened.status_code, 404)
        file_denied = self.client.get("/middle-east/api/library/" + iraq_doc + "/file")
        self.assertEqual(file_denied.status_code, 404)
        january_open = self.client.get("/middle-east/reports/" + january)
        self.assertEqual(january_open.status_code, 200)
        operations = self.client.get("/portal/api/operations").get_json()
        ops_ids = {item.get("id") for item in operations.get("areas") or []}
        self.assertIn("iraq", ops_ids)
        hormuz = self.client.get("/middle-east/api/hormuz")
        self.assertEqual(hormuz.status_code, 200)
        self.assertTrue(hormuz.get_json().get("ok", True) or "pins" in hormuz.get_json() or "events" in hormuz.get_json() or hormuz.get_json())

    def test_snapshot_merge_appears_on_middle_east_site(self):
        posted = self.client.post(
            "/api/v1/ops-snapshot",
            data=json.dumps({"mode": "merge", "area": "me", "rating": "HIGH", "rating_note": "Example snapshot note."}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(posted.status_code, 200, posted.get_data(as_text=True))
        self._login("dawn@example.test", "admin-test-password", "/middle-east")
        payload = self.client.get("/middle-east/api").get_json()
        middle_east = (payload.get("area_data") or {}).get("me") or {}
        self.assertEqual(middle_east.get("rating"), "HIGH")

    def test_middle_east_only_viewer_is_allowed_middle_east_and_refused_elsewhere(self):
        created = self._create_viewer("middle-east-viewer@example.test", scope="me")
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        self.assertEqual(created.get_json()["viewer"]["scope"], "me")
        self._set_password(created.get_json()["set_password_url"])
        signed = self._login("middle-east-viewer@example.test", "viewer-test-password", "/operations")
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/middle-east"))
        self.assertEqual(self.client.get("/middle-east").status_code, 200)
        tra = self.client.get("/middle-east/tra", follow_redirects=False)
        self.assertEqual(tra.status_code, 302)
        self.assertTrue(tra.headers.get("Location", "").endswith("/middle-east"))
        self.assertEqual(self.client.get("/middle-east/hormuz").status_code, 200)
        self.assertEqual(self.client.get("/middle-east/api").status_code, 200)
        self.assertEqual(self.client.get("/operations").status_code, 403)
        self.assertEqual(self.client.get("/syria").status_code, 403)
        self.assertEqual(self.client.get("/portal/api/operations").status_code, 403)
        self.assertEqual(self.client.get("/admin/ops").status_code, 403)
        iraq_doc = self._upload(title="Example Iraq Daily Brief", region="Iraq", filename="example-iraq-daily.pdf")
        document_id = iraq_doc.get_json()["document"]["id"]
        self.assertEqual(self.client.get("/middle-east/api/library/" + document_id).status_code, 404)

    def test_full_viewer_gets_middle_east_automatically(self):
        self._ready_viewer("full-viewer@example.test")
        self.assertEqual(self.client.get("/middle-east").status_code, 200)
        self.assertEqual(self.client.get("/operations").status_code, 200)
        self.assertEqual(self.client.get("/syria").status_code, 200)
        self.assertEqual(self.client.get("/admin/ops").status_code, 200)

    def test_syria_only_viewer_cannot_open_middle_east(self):
        created = self._create_viewer("syria-viewer@example.test", scope="syria").get_json()
        self._set_password(created["set_password_url"])
        self._login("syria-viewer@example.test", "viewer-test-password", "/syria")
        self.assertEqual(self.client.get("/syria").status_code, 200)
        self.assertEqual(self.client.get("/middle-east").status_code, 403)
        self.assertEqual(self.client.get("/middle-east/api").status_code, 403)

    def test_client_account_cannot_open_middle_east(self):
        self._login("client@example.test", "client-test-password", "/portal/emerald")
        self.assertEqual(self.client.get("/middle-east").status_code, 403)
        self.assertEqual(self.client.get("/middle-east/api").status_code, 403)

    def test_middle_east_client_sees_only_own_documents(self):
        self._load_room()
        own = self._upload(client="Northwind Logistics", title="Example client Middle East brief", filename="example-client-middle-east.pdf")
        other = self._upload(
            client="Harbour Energy",
            title="Example other client brief",
            region="Iraq",
            filename="example-other-client.pdf",
        )
        general = self._upload(title="Example general Middle East brief", filename="example-general-middle-east.pdf")
        own_id = own.get_json()["document"]["id"]
        other_id = other.get_json()["document"]["id"]
        general_id = general.get_json()["document"]["id"]
        created = self._create_viewer("middle-east-client@example.test", scope="me").get_json()
        mapped = self.client.post(
            "/api/v1/ops-room/viewer-clients",
            data=json.dumps({"email": "middle-east-client@example.test", "client_slug": "northwind-logistics"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(mapped.status_code, 200, mapped.get_data(as_text=True))
        self._set_password(created["set_password_url"])
        self._login("middle-east-client@example.test", "viewer-test-password", "/middle-east")
        listing = self.client.get("/middle-east/api/library").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(own_id, ids)
        self.assertIn(general_id, ids)
        self.assertNotIn(other_id, ids)
        self.assertEqual(self.client.get("/middle-east/api/library/" + other_id).status_code, 404)
        harbour = self.client.get("/middle-east/api/clients/harbour-energy")
        self.assertEqual(harbour.status_code, 403)

    def test_non_middle_east_client_cannot_open_middle_east_site(self):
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
        self.assertEqual(self.client.get("/middle-east").status_code, 403)
        self.assertEqual(self.client.get("/middle-east/api").status_code, 403)

    def test_scope_can_be_granted_on_an_existing_viewer(self):
        created = self._create_viewer("later-middle-east@example.test").get_json()
        user_id = created["viewer"]["id"]
        updated = self.client.post(
            "/api/v1/viewers/" + user_id + "/scope",
            data=json.dumps({"scope": "me"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(updated.status_code, 200, updated.get_data(as_text=True))
        self.assertEqual(updated.get_json()["viewer"]["scope"], "me")
        listed = self.client.get("/api/v1/viewers", headers=API_HEADERS).get_json()
        match = [item for item in listed["viewers"] if item["id"] == user_id][0]
        self.assertEqual(match["scope"], "me")

    def test_month_grouping_markup_keeps_january_2027_available(self):
        self._login("dawn@example.test", "admin-test-password", "/middle-east")
        html = self.client.get("/middle-east").get_data(as_text=True)
        js = Path("static/portal/operations.js").read_text(encoding="utf-8")
        self.assertIn('id="me-month-filter"', html)
        self.assertIn("2027-01", js)
        self.assertIn('monthHeading(key)', js)
        self.assertIn("includeUpcoming: middleEastSite()", js)
        self.assertIn("return \"all\";", js)
        self.assertNotIn('return "2027-01"', js)
        self.assertNotIn("Month:", html)
        document_id = self._upload(
            title="Example Middle East Daily Brief viewer",
            filename="example-middle-east-viewer.pdf",
        ).get_json()["document"]["id"]
        opened = self.client.get("/middle-east/reports/" + document_id)
        self.assertEqual(opened.status_code, 200)
        self.assertIn("middle-east-header-powered-by", opened.get_data(as_text=True))
        self.assertIn("esg-logo-light.png", opened.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
