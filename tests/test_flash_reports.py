"""Flash report type, country tabs, empty state, and access control."""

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
import portal_library
import portal_ops
import portal_store

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}
FICTIONAL_ROOM = {
    "mode": "replace",
    "as_of": "2026-12-28T08:00:00Z",
    "callout": "Example callout for flash report tests.",
    "areas": {
        "syria": {"rating": "HIGH", "summary": "Example Syria picture."},
        "iraq": {"rating": "MEDIUM", "summary": "Example Iraq picture."},
    },
}
FICTIONAL_CLIENTS = {
    "clients": [
        {"name": "Northwind Logistics", "entity": "Example Entity", "areas": ["Syria"]},
        {"name": "Harbour Energy", "entity": "Example Entity", "areas": ["Iraq"]},
    ]
}


class FlashReportTests(unittest.TestCase):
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

    def _login(self, email: str, password: str, nxt: str = "/operations"):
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
            "title": "Example Syria Daily Brief",
            "region": "Syria",
            "doc_type": "daily",
            "document_date": "2027-01-02",
            "filename": "example-syria-daily.pdf",
        }
        meta.update(overrides)
        data = dict(meta)
        data["file"] = (io.BytesIO(MINIMAL_PDF), meta["filename"])
        return self.client.post("/api/v1/library", data=data, headers=API_HEADERS)

    def test_flash_type_is_accepted_and_daily_uploads_still_work(self):
        self.assertEqual(portal_library.normalize_doc_type("flash"), "flash")
        self.assertEqual(portal_library.normalize_doc_type("Flash Report"), "flash")
        daily = self._upload()
        self.assertEqual(daily.status_code, 201, daily.get_data(as_text=True))
        self.assertEqual(daily.get_json()["document"]["doc_type"], "daily")
        flash = self._upload(
            title="Example Syria Flash Report",
            doc_type="flash report",
            filename="example-syria-flash.pdf",
        )
        self.assertEqual(flash.status_code, 201, flash.get_data(as_text=True))
        document = flash.get_json()["document"]
        self.assertEqual(document["doc_type"], "flash")
        self.assertEqual(document["doc_type_label"], "Flash report")
        listed = self.client.get("/api/v1/library?doc_type=flash", headers=API_HEADERS).get_json()["documents"]
        self.assertEqual([item["title"] for item in listed], ["Example Syria Flash Report"])
        daily_listed = self.client.get("/api/v1/library?doc_type=daily", headers=API_HEADERS).get_json()["documents"]
        self.assertEqual([item["title"] for item in daily_listed], ["Example Syria Daily Brief"])
        catalogue = self.client.get("/api/v1/library", headers=API_HEADERS).get_json()
        type_ids = [item["id"] for item in catalogue.get("doc_types") or []]
        self.assertIn("flash", type_ids)
        self.assertEqual(type_ids[type_ids.index("daily") + 1], "flash")
        rejected = self._upload(title="Example unknown type", doc_type="bulletin", filename="example-unknown.pdf")
        self.assertEqual(rejected.status_code, 400)
        self.assertIn("flash", rejected.get_json()["message"])

    def test_flash_reports_tab_follows_daily_on_country_pages(self):
        self._login("dawn@example.test", "admin-test-password")
        pages = {
            "/operations": "Flash Reports",
            "/syria": "Flash Reports",
            "/middle-east": "Flash Reports",
            "/ksa": "Saudi Arabia Flash Reports",
            "/iraq": "Iraq Flash Reports",
            "/sudan": "Sudan Flash Reports",
            "/kenya": "Kenya Flash Reports",
            "/admin/ops": "Flash Reports",
        }
        for path, label in pages.items():
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn('data-country-report="flash"', html, path)
            self.assertIn(label, html, path)
            daily_at = html.find('data-country-report="daily"')
            flash_at = html.find('data-country-report="flash"')
            weekly_at = html.find('data-country-report="weekly"')
            self.assertGreater(flash_at, daily_at, path)
            self.assertGreater(weekly_at, flash_at, path)
        self.assertEqual(self.client.get("/syria/flash").status_code, 200)
        self.assertEqual(self.client.get("/iraq/flash").status_code, 200)
        self.assertEqual(self.client.get("/middle-east/flash").status_code, 200)
        ops_js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        admin_js = self.client.get("/static/portal/ops.js").get_data(as_text=True)
        for script in (ops_js, admin_js):
            self.assertIn("Flash Reports", script)
            self.assertIn("flash-alert-badge", script)
            self.assertIn("#FF0000", script)
            self.assertIn("Issued - ", script)
            self.assertIn("Asia/Damascus", script)
            self.assertIn("Asia/Baghdad", script)
            self.assertIn("Asia/Riyadh", script)
            self.assertNotIn(" GMT", script)
            self.assertNotIn("Issued:", script)

    def test_flash_empty_state_copy_is_present(self):
        ops_js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        admin_js = self.client.get("/static/portal/ops.js").get_data(as_text=True)
        for script in (ops_js, admin_js):
            self.assertIn("No flash reports issued", script)
            self.assertIn("Flash reports are issued when an incident meets a defined trigger.", script)
            self.assertIn("flash-month-filter", script)

    def test_flash_listing_and_files_follow_country_access(self):
        self._load_room()
        daily = self._upload()
        syria_flash = self._upload(
            title="Example Syria Flash Report",
            doc_type="flash",
            filename="example-syria-flash.pdf",
        )
        iraq_flash = self._upload(
            title="Example Iraq Flash Report",
            region="Iraq",
            doc_type="flash",
            filename="example-iraq-flash.pdf",
        )
        tagged = self._upload(
            title="Example client Syria Flash Report",
            doc_type="flash",
            client="Northwind Logistics",
            filename="example-client-syria-flash.pdf",
        )
        other_client = self._upload(
            title="Example other client Flash Report",
            doc_type="flash",
            client="Harbour Energy",
            filename="example-other-client-flash.pdf",
        )
        for uploaded in (daily, syria_flash, iraq_flash, tagged, other_client):
            self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        syria_id = syria_flash.get_json()["document"]["id"]
        iraq_id = iraq_flash.get_json()["document"]["id"]
        tagged_id = tagged.get_json()["document"]["id"]
        other_id = other_client.get_json()["document"]["id"]

        anonymous = self.client.get("/syria/api/library?type=flash")
        self.assertEqual(anonymous.status_code, 401)
        denied_upload = self.client.post(
            "/api/v1/library",
            data={
                "title": "Example Syria Flash Report",
                "region": "Syria",
                "doc_type": "flash",
                "document_date": "2027-01-02",
                "file": (io.BytesIO(MINIMAL_PDF), "example-syria-flash.pdf"),
            },
        )
        self.assertEqual(denied_upload.status_code, 401)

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
        listing = self.client.get("/syria/api/library?type=flash").get_json()
        ids = {item["id"] for item in listing.get("documents") or []}
        self.assertIn(syria_id, ids)
        self.assertIn(tagged_id, ids)
        self.assertNotIn(iraq_id, ids)
        self.assertNotIn(other_id, ids)
        self.assertEqual(self.client.get("/syria/api/library/" + iraq_id).status_code, 404)
        self.assertEqual(self.client.get("/syria/api/library/" + syria_id + "/file").status_code, 200)
        self.assertEqual(self.client.get("/iraq").status_code, 403)
        self.assertEqual(self.client.get("/iraq/api/library?type=flash").status_code, 403)
        viewer_upload = self.client.post(
            "/api/v1/library",
            data={
                "title": "Example Syria Flash Report",
                "region": "Syria",
                "doc_type": "flash",
                "document_date": "2027-01-03",
                "file": (io.BytesIO(MINIMAL_PDF), "example-syria-flash-2.pdf"),
            },
        )
        self.assertEqual(viewer_upload.status_code, 403)

        self.client.get("/portal/logout")
        iraq_viewer = self._create_viewer("iraq-viewer@example.test", scope="iraq").get_json()
        iraq_mapped = self.client.post(
            "/api/v1/ops-room/viewer-clients",
            data=json.dumps({"email": "iraq-viewer@example.test", "client_slug": "harbour-energy"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(iraq_mapped.status_code, 200, iraq_mapped.get_data(as_text=True))
        self._set_password(iraq_viewer["set_password_url"])
        self._login("iraq-viewer@example.test", "viewer-test-password", "/iraq")
        iraq_listing = self.client.get("/iraq/api/library?type=flash").get_json()
        iraq_ids = {item["id"] for item in iraq_listing.get("documents") or []}
        self.assertIn(iraq_id, iraq_ids)
        self.assertNotIn(syria_id, iraq_ids)
        self.assertEqual(self.client.get("/syria").status_code, 403)
        self.assertEqual(self.client.get("/syria/api/library?type=flash").status_code, 403)

        self.client.get("/portal/logout")
        self._login("dawn@example.test", "admin-test-password", "/operations")
        operations = self.client.get("/portal/api/operations/library?region=Syria&type=flash").get_json()
        operations_ids = {item["id"] for item in operations.get("documents") or []}
        self.assertIn(syria_id, operations_ids)
        self.assertNotIn(iraq_id, operations_ids)
        daily_listing = self.client.get("/portal/api/operations/library?region=Syria&type=daily").get_json()
        self.assertIn("Example Syria Daily Brief", [item["title"] for item in daily_listing.get("documents") or []])


if __name__ == "__main__":
    unittest.main()
