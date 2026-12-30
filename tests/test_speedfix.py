"""Operations loading stays bounded with a large governorate library."""

from __future__ import annotations

import io
import os
import tempfile
import time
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

GOVERNORATES = (
    "damascus", "rif-dimashq", "aleppo", "idlib", "latakia", "tartus", "hama",
    "homs", "raqqa", "deir-ez-zor", "al-hasakah", "daraa", "quneitra", "as-suwayda",
)
KINDS = ("daily", "weekly", "monthly")


class SpeedFixTests(unittest.TestCase):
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

    def _insert_governorate_documents(self, count: int = 1500):
        for index in range(count):
            governorate = GOVERNORATES[index % len(GOVERNORATES)]
            kind = KINDS[index % len(KINDS)]
            portal_store.upsert_library_document(
                {
                    "tenant": "emerald",
                    "identity_key": f"speed-{index}",
                    "title": f"Example {governorate} {kind} {index}",
                    "region": "Deir ez-Zor" if governorate == "deir-ez-zor" else "Syria",
                    "doc_type": kind,
                    "document_date": f"2026-{(index % 12) + 1:02d}-{(index % 27) + 1:02d}",
                    "client": "",
                    "note": "",
                    "filename": f"speed-{index}.pdf",
                    "content_type": "application/pdf",
                    "size_bytes": 32,
                    "sha256": f"{index:064d}"[-64:],
                    "blob_path": "",
                    "created_by": "test",
                    "governorate": governorate,
                }
            )

    def test_operations_and_library_stay_responsive_with_1500_governorate_documents(self):
        self._insert_governorate_documents()
        self.client.get("/portal/api/operations")
        started = time.perf_counter()
        operations = self.client.get("/portal/api/operations")
        operations_seconds = time.perf_counter() - started
        self.assertEqual(operations.status_code, 200)
        self.assertTrue(operations.get_json()["ok"])
        self.assertLess(operations_seconds, 1.0)

        started = time.perf_counter()
        listing = self.client.get("/portal/api/operations/library?governorate=al-hasakah&page_size=100")
        listing_seconds = time.perf_counter() - started
        payload = listing.get_json()
        self.assertEqual(listing.status_code, 200)
        self.assertGreater(payload["count"], 0)
        self.assertTrue(all(item.get("governorate") == "al-hasakah" or item.get("routed_governorate") == "al-hasakah" for item in payload["documents"]))
        self.assertLess(listing_seconds, 1.0)

        admin = self.client.get("/portal/api/admin/library?governorate=al-hasakah")
        self.assertEqual(admin.status_code, 200)
        self.assertGreater(len(admin.get_json()["documents"]), 0)

    def test_pages_stamp_the_signed_in_user_and_viewer_markup_is_readable(self):
        operations = self.client.get("/operations").get_data(as_text=True)
        admin = self.client.get("/admin/ops").get_data(as_text=True)
        self.assertIn("data-portal-user=", operations)
        self.assertIn("data-portal-user=", admin)
        viewer = Path("static/portal/admin-library-view.html").read_text(encoding="utf-8")
        self.assertIn("library-viewer-page", viewer)
        self.assertIn("Private library", viewer)
        self.assertIn("Sign out", viewer)
        self.assertNotIn("portal.css", viewer)
        css = Path("static/portal/admin-library.css").read_text(encoding="utf-8")
        self.assertIn("body.library-viewer-page", css)
        self.assertIn("flex-wrap: wrap", css)
        ops_js = Path("static/portal/operations.js").read_text(encoding="utf-8")
        admin_js = Path("static/portal/ops.js").read_text(encoding="utf-8")
        self.assertIn("state.govBriefSeq", ops_js)
        self.assertIn("state.govBriefSeq", admin_js)
        self.assertIn("emerald-ops-cache:", ops_js)
        self.assertIn("clearPortalCaches", ops_js)
        self.assertIn("sessionStorage", admin_js)


if __name__ == "__main__":
    unittest.main()
