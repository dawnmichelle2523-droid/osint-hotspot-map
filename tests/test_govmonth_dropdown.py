"""Governorate report tabs filter by document month and keep title-routed briefs off Syria tabs."""

from __future__ import annotations

import io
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
import syria_governorates

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}


class GovMonthDropdownTests(unittest.TestCase):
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
            "title": "Example Hama Daily",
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

    def test_title_routed_brief_leaves_national_syria_tabs(self):
        routed = self._upload(
            title="Example Al-Hasakah Daily Brief 25 Dec 2026",
            region="Syria",
            doc_type="daily",
            document_date="2026-12-25",
            governorate="",
            filename="hasakah-title.pdf",
        )
        passing = self._upload(
            title="Example Syria Daily Brief on clashes near Hama",
            region="Syria",
            doc_type="daily",
            document_date="2026-12-24",
            governorate="",
            filename="syria-passing.pdf",
        )
        national = self._upload(
            title="Example Syria Daily Brief",
            region="Syria",
            doc_type="daily",
            document_date="2026-12-23",
            governorate="",
            filename="syria-daily.pdf",
        )
        for response in (routed, passing, national):
            self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        self.assertEqual(syria_governorates.document_governorate(routed.get_json()["document"]), "al-hasakah")
        self.assertEqual(syria_governorates.document_governorate(passing.get_json()["document"]), "")

        for path in (
            "/portal/api/operations/library?region=Syria&type=daily&page_size=100",
            "/portal/api/admin/library?region=Syria&type=daily",
        ):
            titles = [item["title"] for item in self.client.get(path).get_json()["documents"]]
            self.assertIn("Example Syria Daily Brief", titles)
            self.assertIn("Example Syria Daily Brief on clashes near Hama", titles)
            self.assertNotIn("Example Al-Hasakah Daily Brief 25 Dec 2026", titles)

        hasakah = self.client.get("/portal/api/operations/library?governorate=Al-Hasakah&type=daily&page_size=100").get_json()
        self.assertEqual([item["title"] for item in hasakah["documents"]], ["Example Al-Hasakah Daily Brief 25 Dec 2026"])
        admin_hasakah = self.client.get("/portal/api/admin/library?governorate=al-hasakah&type=daily").get_json()
        self.assertIn("Example Al-Hasakah Daily Brief 25 Dec 2026", [item["title"] for item in admin_hasakah["documents"]])

    def test_month_dropdown_markup_and_three_month_listing(self):
        uploads = (
            ("Example Hama Daily October", "2026-10-12", "hama-oct.pdf"),
            ("Example Hama Daily November", "2026-11-08", "hama-nov.pdf"),
            ("Example Hama Daily December", "2026-12-03", "hama-dec.pdf"),
            ("Example Deir ez-Zor Daily October", "2026-10-04", "dez-oct.pdf"),
            ("Example Deir ez-Zor Daily December", "2026-12-02", "dez-dec.pdf"),
        )
        for title, document_date, filename in uploads:
            governorate = "Deir ez-Zor" if "Deir" in title else "Hama"
            region = "Deir ez-Zor" if governorate == "Deir ez-Zor" else "Syria"
            response = self._upload(
                title=title,
                region=region,
                document_date=document_date,
                governorate=governorate,
                filename=filename,
            )
            self.assertEqual(response.status_code, 201, response.get_data(as_text=True))

        hama = self.client.get("/portal/api/operations/library?governorate=Hama&type=daily&page_size=100").get_json()
        months = sorted({str(item["document_date"])[:7] for item in hama["documents"]})
        self.assertEqual(months, ["2026-10", "2026-11", "2026-12"])
        self.assertEqual(hama["documents"][0]["title"], "Example Hama Daily December")

        operations = self.client.get("/operations").get_data(as_text=True)
        admin = self.client.get("/admin/ops").get_data(as_text=True)
        self.assertIn('id="governorate-month"', operations)
        self.assertIn('id="dez-month"', operations)
        self.assertIn('id="ops-governorate-month"', admin)
        self.assertIn('id="ops-dez-month"', admin)
        self.assertIn("Month", operations)
        self.assertNotIn("Month:", operations)
        self.assertNotIn("Month:", admin)
        ops_js = Path("static/portal/operations.js").read_text(encoding="utf-8")
        admin_js = Path("static/portal/ops.js").read_text(encoding="utf-8")
        self.assertIn("All months", ops_js)
        self.assertIn("All months", admin_js)
        self.assertIn("document_date", ops_js)
        self.assertIn("sessionStorage", ops_js)
        self.assertIn("sessionStorage", admin_js)
        self.assertNotIn("Show more", ops_js)
        self.assertNotIn("Show more", admin_js)


if __name__ == "__main__":
    unittest.main()
