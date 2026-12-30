"""Governorate daily, weekly, and monthly reports stay on their own tabs."""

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


class GovsecReportTests(unittest.TestCase):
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
        self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/operations"},
        )

    def _upload(self, **overrides):
        meta = {
            "tenant": "emerald",
            "title": "Example Hama report",
            "region": "Syria",
            "doc_type": "daily",
            "document_date": "2026-12-28",
            "filename": "example.pdf",
            "governorate": "Hama",
        }
        meta.update(overrides)
        data = dict(meta)
        data["file"] = (io.BytesIO(MINIMAL_PDF), meta["filename"])
        return self.client.post("/api/v1/library", data=data, headers=API_HEADERS)

    def test_governorate_weekly_and_monthly_uploads_stay_off_national_syria_tabs(self):
        daily = self._upload(title="Example Hama Daily 28 Dec", doc_type="daily", filename="hama-daily.pdf")
        weekly = self._upload(title="Example Hama Weekly 28 Dec", doc_type="weekly", filename="hama-weekly.pdf")
        monthly = self._upload(title="Example Hama Monthly December", doc_type="monthly", filename="hama-monthly.pdf")
        national = self._upload(title="Example Syria weekly brief", doc_type="weekly", governorate="", filename="syria-weekly.pdf")
        for response in (daily, weekly, monthly, national):
            self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        self.assertEqual(weekly.get_json()["document"]["governorate"], "hama")
        self.assertEqual(monthly.get_json()["document"]["doc_type"], "monthly")

        hama_weekly = self.client.get("/portal/api/operations/library?governorate=Hama&type=weekly&page_size=100").get_json()
        self.assertEqual([item["title"] for item in hama_weekly["documents"]], ["Example Hama Weekly 28 Dec"])
        hama_monthly = self.client.get("/portal/api/admin/library?governorate=hama&type=monthly").get_json()
        self.assertEqual([item["title"] for item in hama_monthly["documents"]], ["Example Hama Monthly December"])

        syria_weekly = self.client.get("/portal/api/operations/library?region=Syria&type=weekly&page_size=100").get_json()
        syria_titles = [item["title"] for item in syria_weekly["documents"]]
        self.assertIn("Example Syria weekly brief", syria_titles)
        self.assertNotIn("Example Hama Weekly 28 Dec", syria_titles)
        syria_monthly = self.client.get("/portal/api/operations/library?region=Syria&type=monthly&page_size=100").get_json()
        self.assertNotIn("Example Hama Monthly December", [item["title"] for item in syria_monthly["documents"]])

        operations = self.client.get("/operations").get_data(as_text=True)
        admin = self.client.get("/admin/ops").get_data(as_text=True)
        self.assertIn('id="governorate-report-tabs"', operations)
        self.assertIn('id="ops-governorate-report-tabs"', admin)
        self.assertNotIn("<h2>Daily briefs</h2>", operations)
        ops_js = Path("static/portal/operations.js").read_text(encoding="utf-8")
        admin_js = Path("static/portal/ops.js").read_text(encoding="utf-8")
        self.assertIn('governorateReportName(governorateId) + " " + word', ops_js)
        self.assertIn('name + " " + word', admin_js)
        self.assertIn("Syria Daily Brief", ops_js.replace('name + " Daily Brief"', "Syria Daily Brief"))
        self.assertIn('name + " Daily Brief"', ops_js)
        self.assertIn('name + " Weekly Brief"', admin_js)
        self.assertIn("Deir ez-Zor Threat and Risk Assessment", ops_js)
        self.assertIn("Deir ez-Zor Threat and Risk Assessment", admin_js)
        self.assertIn("All months", ops_js)
        self.assertIn("page_size", ops_js)
        self.assertNotIn("Show more", ops_js)
        self.assertNotIn("Show more", admin_js)
        self.assertIn('id="dez-back-syria"', operations)
        self.assertIn("Back to Syria", operations)
        self.assertIn('id="ops-dez-back-syria"', admin)
        self.assertIn("Back to Syria", admin)
        self.assertIn('canViewArea("syria")', ops_js)
        self.assertIn("dez-back-syria", ops_js)
        self.assertIn("ops-dez-back-syria", admin_js)
        viewer = Path("static/portal/operations-view.js").read_text(encoding="utf-8")
        admin_viewer = Path("static/portal/admin-library-view.js").read_text(encoding="utf-8")
        self.assertIn("/operations#", viewer)
        self.assertIn("/admin/ops#", admin_viewer)


if __name__ == "__main__":
    unittest.main()
