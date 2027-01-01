"""Standalone Syria site: shared operations data, scoped access, Syria branding."""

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
    "callout": "Example callout for the Syria site.",
    "areas": {
        "syria": {"rating": "HIGH", "summary": "Example Syria picture."},
        "iraq": {"rating": "MEDIUM", "summary": "Example Iraq picture."},
        "sudan": {"rating": "EXTREME", "summary": "Example Sudan picture."},
    },
}
FICTIONAL_CLIENTS = {
    "clients": [
        {"name": "Northwind Logistics", "entity": "Example Entity", "areas": ["Syria"]},
        {"name": "Harbour Energy", "entity": "Example Entity", "areas": ["Iraq"]},
    ]
}


class SyriaSiteTests(unittest.TestCase):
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

    def _login(self, email: str, password: str, nxt: str = "/syria"):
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
        signed = self._login(email, "viewer-test-password", "/syria" if scope == "syria" else "/operations")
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
            "title": "Example Syria Daily Brief",
            "region": "Syria",
            "doc_type": "daily",
            "document_date": "2026-12-28",
            "filename": "example-syria-daily.pdf",
        }
        meta.update(overrides)
        data = dict(meta)
        data["file"] = (io.BytesIO(MINIMAL_PDF), meta["filename"])
        return self.client.post("/api/v1/library", data=data, headers=API_HEADERS)

    def test_anonymous_syria_redirects_to_signin_and_returns(self):
        page = self.client.get("/syria")
        self.assertEqual(page.status_code, 302)
        location = page.headers.get("Location", "")
        self.assertIn("/portal/login", location)
        self.assertIn("next=/syria", location)
        signin = self.client.get("/portal/login?next=/syria")
        html = signin.get_data(as_text=True)
        self.assertIn("emerald-solutions-syria-logo.png", html)
        self.assertIn("Powered by", html)
        self.assertIn("Emerald GeoRiskGlobal", html)
        self.assertNotIn("emerald-georiskglobal-light.webp", html.split("Powered by")[0])
        signed = self._login("dawn@example.test", "admin-test-password", "/syria")
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/syria"))

    def test_staff_can_open_syria_and_operations_stays_intact(self):
        self._login("dawn@example.test", "admin-test-password", "/operations")
        operations = self.client.get("/operations")
        self.assertEqual(operations.status_code, 200)
        ops_html = operations.get_data(as_text=True)
        self.assertIn("/static/portal/brand/emerald-georiskglobal-light.webp", ops_html)
        self.assertIn("Open Syria site", ops_html)
        self.assertNotIn("syria-powered-by", ops_html)
        syria = self.client.get("/syria")
        self.assertEqual(syria.status_code, 200)
        html = syria.get_data(as_text=True)
        self.assertIn('data-site="syria"', html)
        self.assertIn("/static/portal/brand/syria/emerald-solutions-syria-logo.png", html)
        self.assertIn("/static/portal/brand/syria/emerald-solutions-syria-logo-dark.png", html)
        self.assertIn("syria-header-powered-by", html)
        self.assertIn("Powered by", html)
        self.assertIn("/static/emerald-georiskglobal-light-horizontal.png", html)
        self.assertIn("/static/emerald-georiskglobal-dark-horizontal.png", html)
        self.assertIn('id="syria-month"', html)
        self.assertNotIn("Month:", html)
        self.assertIn("Daily briefs", html)
        self.assertIn("Country Threat and Risk Assessment", html)
        self.assertIn("Governorates", html)
        self.assertIn('class="ops-room syria-site"', html)
        admin = self.client.get("/admin/ops")
        self.assertEqual(admin.status_code, 200)
        self.assertIn("/static/portal/brand/emerald-georiskglobal-light.webp", admin.get_data(as_text=True))

    def test_syria_payload_uses_shared_ops_room_data_and_hides_other_countries(self):
        self._load_room()
        syria_doc = self._upload().get_json()["document"]["id"]
        iraq_doc = self._upload(
            title="Example Iraq Daily Brief",
            region="Iraq",
            filename="example-iraq-daily.pdf",
        ).get_json()["document"]["id"]
        self._login("dawn@example.test", "admin-test-password", "/syria")
        payload = self.client.get("/syria/api").get_json()
        self.assertTrue(payload["ok"])
        area_ids = {item.get("id") for item in payload.get("areas") or []}
        self.assertTrue(area_ids <= {"syria", "dez"})
        self.assertNotIn("iraq", payload.get("area_data") or {})
        self.assertEqual((payload.get("area_data") or {}).get("syria", {}).get("rating"), "HIGH")
        listing = self.client.get("/syria/api/library?type=daily").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(syria_doc, ids)
        self.assertNotIn(iraq_doc, ids)
        latest = ((payload.get("area_data") or {}).get("syria") or {}).get("latest_pdf") or {}
        self.assertTrue(str(latest.get("open_path") or "").startswith("/syria/reports/"))
        self.assertNotIn("/operations/reports/", str(latest.get("open_path") or ""))
        opened = self.client.get("/syria/api/library/" + iraq_doc)
        self.assertEqual(opened.status_code, 404)
        file_denied = self.client.get("/syria/api/library/" + iraq_doc + "/file")
        self.assertEqual(file_denied.status_code, 404)
        operations = self.client.get("/portal/api/operations").get_json()
        ops_ids = {item.get("id") for item in operations.get("areas") or []}
        self.assertIn("iraq", ops_ids)

    def test_snapshot_merge_appears_on_syria_site(self):
        posted = self.client.post(
            "/api/v1/ops-snapshot",
            data=json.dumps({"mode": "merge", "area": "syria", "rating": "HIGH", "rating_note": "Example snapshot note."}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(posted.status_code, 200, posted.get_data(as_text=True))
        self._login("dawn@example.test", "admin-test-password", "/syria")
        payload = self.client.get("/syria/api").get_json()
        syria = (payload.get("area_data") or {}).get("syria") or {}
        self.assertEqual(syria.get("rating"), "HIGH")

    def test_syria_only_viewer_is_allowed_syria_and_refused_elsewhere(self):
        created = self._create_viewer("syria-viewer@example.test", scope="syria")
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        self.assertEqual(created.get_json()["viewer"]["scope"], "syria")
        self._set_password(created.get_json()["set_password_url"])
        signed = self._login("syria-viewer@example.test", "viewer-test-password", "/operations")
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/syria"))
        self.assertEqual(self.client.get("/syria").status_code, 200)
        self.assertEqual(self.client.get("/syria/tra").status_code, 200)
        self.assertEqual(self.client.get("/syria/api").status_code, 200)
        self.assertEqual(self.client.get("/operations").status_code, 403)
        self.assertEqual(self.client.get("/operations?area=iraq").status_code, 403)
        self.assertEqual(self.client.get("/portal/api/operations").status_code, 403)
        self.assertEqual(self.client.get("/admin/ops").status_code, 403)
        self.assertEqual(self.client.get("/portal/api/admin/ops").status_code, 403)
        iraq_doc = self._upload(title="Example Iraq Daily Brief", region="Iraq", filename="example-iraq-daily.pdf")
        document_id = iraq_doc.get_json()["document"]["id"]
        self.assertEqual(self.client.get("/syria/api/library/" + document_id).status_code, 404)

    def test_full_viewer_gets_syria_automatically(self):
        self._ready_viewer("full-viewer@example.test")
        self.assertEqual(self.client.get("/syria").status_code, 200)
        self.assertEqual(self.client.get("/operations").status_code, 200)
        self.assertEqual(self.client.get("/admin/ops").status_code, 200)

    def test_client_account_cannot_open_syria(self):
        self._login("client@example.test", "client-test-password", "/portal/emerald")
        self.assertEqual(self.client.get("/syria").status_code, 403)
        self.assertEqual(self.client.get("/syria/api").status_code, 403)

    def test_syria_client_sees_only_own_documents(self):
        self._load_room()
        own = self._upload(client="Northwind Logistics", title="Example client Syria brief", filename="example-client-syria.pdf")
        other = self._upload(client="Harbour Energy", title="Example other client brief", filename="example-other-client.pdf")
        general = self._upload(title="Example general Syria brief", filename="example-general-syria.pdf")
        own_id = own.get_json()["document"]["id"]
        other_id = other.get_json()["document"]["id"]
        general_id = general.get_json()["document"]["id"]
        created = self._create_viewer("syria-client@example.test", scope="syria").get_json()
        mapped = self.client.post(
            "/api/v1/ops-room/viewer-clients",
            data=json.dumps({"email": "syria-client@example.test", "client_slug": "northwind-logistics"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(mapped.status_code, 200, mapped.get_data(as_text=True))
        self._set_password(created["set_password_url"])
        self._login("syria-client@example.test", "viewer-test-password", "/syria")
        listing = self.client.get("/syria/api/library").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(own_id, ids)
        self.assertIn(general_id, ids)
        self.assertNotIn(other_id, ids)
        self.assertEqual(self.client.get("/syria/api/library/" + other_id).status_code, 404)
        harbour = self.client.get("/syria/api/clients/harbour-energy")
        self.assertEqual(harbour.status_code, 403)

    def test_non_syria_client_cannot_open_syria_site(self):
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
        self.assertEqual(self.client.get("/syria").status_code, 403)
        self.assertEqual(self.client.get("/syria/api").status_code, 403)

    def test_scope_can_be_granted_on_an_existing_viewer(self):
        created = self._create_viewer("later-syria@example.test").get_json()
        user_id = created["viewer"]["id"]
        updated = self.client.post(
            "/api/v1/viewers/" + user_id + "/scope",
            data=json.dumps({"scope": "syria"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(updated.status_code, 200, updated.get_data(as_text=True))
        self.assertEqual(updated.get_json()["viewer"]["scope"], "syria")
        listed = self.client.get("/api/v1/viewers", headers=API_HEADERS).get_json()
        match = [item for item in listed["viewers"] if item["id"] == user_id][0]
        self.assertEqual(match["scope"], "syria")

    def test_syria_lists_include_deir_ez_zor_and_keep_operations_region_filter(self):
        syria_doc = self._upload().get_json()["document"]["id"]
        dez_doc = self._upload(
            title="Example Deir ez-Zor Daily Brief",
            region="Deir ez-Zor",
            governorate="deir-ez-zor",
            filename="example-dez-daily.pdf",
        ).get_json()["document"]["id"]
        self._login("dawn@example.test", "admin-test-password", "/syria")
        listing = self.client.get("/syria/api/library?region=Syria&type=daily&page_size=100").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(syria_doc, ids)
        self.assertIn(dez_doc, ids)
        opened = self.client.get("/syria/reports/" + dez_doc)
        self.assertEqual(opened.status_code, 200)
        viewer_html = opened.get_data(as_text=True)
        self.assertIn("emerald-solutions-syria-logo.png", viewer_html)
        self.assertIn("syria-header-powered-by", viewer_html)
        operations = self.client.get("/portal/api/operations/library?region=Syria&type=daily&page_size=100").get_json()
        ops_ids = {item["id"] for item in operations.get("documents") or []}
        self.assertIn(syria_doc, ops_ids)
        self.assertNotIn(dez_doc, ops_ids)

    def test_syria_governorate_payload_matches_operations_room(self):
        posted = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "syria": {
                            "governorates": {
                                "aleppo": {
                                    "period": "22 to 28 Dec",
                                    "incidents": [
                                        {
                                            "id": "ex-alp-1",
                                            "date": "2026-12-28",
                                            "place": "Example Aleppo district",
                                            "title": "Example checkpoint stop in Aleppo",
                                            "category": "Security",
                                        }
                                    ],
                                }
                            }
                        }
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(posted.status_code, 200, posted.get_data(as_text=True))
        approved = self.client.post(
            "/api/v1/ops-room/governorate-ratings",
            data=json.dumps(
                {
                    "governorate": "Aleppo",
                    "rating": "HIGH",
                    "reference": "ESS-TRA-SYR-001 Rev 3.2",
                    "effective_date": "2026-12-31",
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(approved.status_code, 200, approved.get_data(as_text=True))
        self._login("dawn@example.test", "admin-test-password", "/syria")
        operations = self.client.get("/portal/api/operations").get_json()["area_data"]["syria"]
        syria = self.client.get("/syria/api").get_json()["area_data"]["syria"]
        self.assertEqual(syria.get("governorates"), operations.get("governorates"))
        self.assertEqual(syria.get("ratings"), operations.get("ratings"))
        self.assertEqual(syria.get("places"), operations.get("places"))
        self.assertEqual(syria.get("pins"), operations.get("pins"))
        self.assertEqual((syria.get("governorates") or {}).get("aleppo", {}).get("rating"), "HIGH")
        self.assertEqual((syria.get("governorates") or {}).get("aleppo", {}).get("period"), "22 to 28 Dec")
        ui = Path("static/portal/governorates-ui.js").read_text(encoding="utf-8")
        operations_js = Path("static/portal/operations.js").read_text(encoding="utf-8")
        self.assertIn("gridHtml", ui)
        self.assertIn('api.gridHtml(areaData("syria")', operations_js)
        html = self.client.get("/syria").get_data(as_text=True)
        self.assertIn("/static/portal/governorates-ui.js", html)
        self.assertIn('id="governorate-grid"', html)
