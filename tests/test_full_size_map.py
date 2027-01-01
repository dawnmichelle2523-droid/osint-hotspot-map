"""Full-size all-areas map overlay stays available on the operations pages."""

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
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY"):
    os.environ.pop(_name, None)

import app as app_module
import portal_auth
import portal_store

ROOT = Path(__file__).resolve().parents[1]


class FullSizeMapTests(unittest.TestCase):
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
        self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/operations"},
        )

    def test_overlay_controls_are_on_operations_and_admin_pages(self):
        operations = self.client.get("/operations").get_data(as_text=True)
        admin = self.client.get("/admin/ops").get_data(as_text=True)
        for html in (operations, admin):
            self.assertIn("Full size map", html)
            self.assertIn('id="full-map-overlay"', html)
            self.assertIn('id="full-map-country"', html)
            self.assertIn('id="full-map-category"', html)
            self.assertIn('id="full-map-close"', html)
            self.assertIn("full-map.js", html)
            self.assertIn("viewport-fit=cover", html)
            self.assertIn(">Country <select", html)
            self.assertIn(">Category <select", html)
        script = (ROOT / "static/portal/full-map.js").read_text(encoding="utf-8")
        css = (ROOT / "static/portal/full-map.css").read_text(encoding="utf-8")
        self.assertIn("All areas", script)
        self.assertIn("-82.3666", script)
        self.assertIn("#00B050", script)
        self.assertIn("#FFC000", script)
        self.assertIn("#FF0000", script)
        self.assertIn("#000000", script)
        self.assertIn("Escape", script)
        self.assertIn("safe-area-inset", css)
        self.assertIn("position:fixed", css)
        self.assertNotIn("requestFullscreen()", script.replace("overlay.requestFullscreen", ""))


if __name__ == "__main__":
    unittest.main()
