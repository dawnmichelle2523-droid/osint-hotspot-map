"""Emerald GeoRisk global view: admin gate, snapshot fields, and rendering hooks."""

from __future__ import annotations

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
os.environ.pop("EMERALD_GLOBAL_VIEW", None)
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY"):
    os.environ.pop(_name, None)

import app as app_module
import portal_auth
import portal_global
import portal_ops
import portal_store

FIXTURE = {
    "mode": "replace",
    "tenant": "emerald",
    "as_of": "2027-01-02T08:00:00Z",
    "areas": {
        "syria": {"rating": "HIGH"},
        "ukraine": {"rating": "EXTREME"},
    },
    "global": {
        "countries": {
            "jordan": {
                "rating": "MEDIUM",
                "rating_raised_at": "2027-01-02T07:10:00Z",
                "movement": "Controlled movement",
                "movement_today": "Raised today",
                "trend": "Rising",
                "incidents_today": 2,
                "killed": 0,
                "injured": 1,
                "bottom_line": "Sample bottom line for Jordan.",
                "changed_today": True,
            },
            "gaza": {
                "rating": "EXTREME",
                "movement": "Essential movement only",
                "trend": "Steady",
                "bottom_line": "Sample bottom line for Gaza.",
            },
        },
        "advisory_changes": [
            {
                "body": "US",
                "country": "jordan",
                "previous_level": "Level 2",
                "new_level": "Level 3",
                "at": "2027-01-02T08:00:00Z",
            },
            {
                "body": "UK FCDO",
                "country": "kenya",
                "previous_level": "Advise against all but essential travel",
                "new_level": "Advise against all travel",
                "at": "2027-01-01T12:00:00Z",
            },
        ],
        "official_alerts": [
            {
                "source": "Example Ministry",
                "kind": "ministry",
                "title": "Sample filed statement",
                "detail": "Neutral fixture text.",
                "verified": True,
                "at": "2027-01-02T07:40:00Z",
                "country": "jordan",
            },
            {
                "source": "Example Embassy",
                "kind": "embassy",
                "title": "Sample unverified statement",
                "detail": "Neutral fixture text.",
                "verified": False,
                "at": "2027-01-02T07:50:00Z",
                "country": "jordan",
            },
        ],
        "source_health": [
            {"source": "US State Department", "last_checked": "2027-01-02T08:05:00Z", "state": "checked"},
            {"source": "UK FCDO", "last_checked": "2027-01-02T08:04:00Z", "state": "checked"},
        ],
    },
}


class GlobalViewTests(unittest.TestCase):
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
        os.environ.pop("EMERALD_GLOBAL_VIEW", None)
        portal_store.reset_for_tests(Path(self._tmpdir.name))
        portal_auth.seed_accounts()
        portal_ops.clear_live_cache()
        self.client = app_module.app.test_client()

    def _login(self, email: str, password: str):
        return self.client.post(
            "/portal/login",
            data={"email": email, "password": password, "tenant": "emerald", "next": "/admin/global"},
            follow_redirects=False,
        )

    def _ingest(self, payload, key="portal-test-api-key"):
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
        return self.client.post("/api/v1/ops-snapshot", data=json.dumps(payload), headers=headers)

    def test_unauthenticated_global_page_redirects_to_login(self):
        page = self.client.get("/admin/global")
        self.assertEqual(page.status_code, 302)
        self.assertIn("/portal/login", page.headers.get("Location", ""))
        api = self.client.get("/portal/api/admin/global?tenant=emerald")
        self.assertEqual(api.status_code, 401)

    def test_client_cannot_open_global_view(self):
        self._login("client@example.test", "client-test-password")
        self.assertEqual(self.client.get("/admin/global").status_code, 403)
        self.assertEqual(self.client.get("/portal/api/admin/global").status_code, 403)

    def test_admin_page_is_emerald_georisk_and_ops_still_renders(self):
        self._login("dawn@example.test", "admin-test-password")
        page = self.client.get("/admin/global")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        for needle in (
            "Emerald GeoRisk",
            "Global view",
            "Our countries",
            "Changed today",
            "figure-strip",
            "Advisory level changes",
            "Official alerts",
            "Statements are unverified",
            "Unverified statements",
            "Country risk",
            "Official sources",
            "/static/portal/global.js",
            "Europe and Americas",
        ):
            self.assertIn(needle, html)
        self.assertNotIn("Sicuro", html)
        js_response = self.client.get("/static/portal/global.js")
        js = js_response.get_data(as_text=True)
        js_response.close()
        self.assertIn("/static/portal/flags/4x3/", js)
        self.assertIn("risk-graph", js)
        self.assertIn("incident-ring", js)
        self.assertIn("figure-strip", js)
        self.assertNotIn("Sample ", js)
        self.assertIn('gaza: "ps"', js)
        self.assertIn('westbank: "ps"', js)
        self.assertNotIn("🇸🇾", js)
        for code in ("sy", "iq", "sa", "ir", "il", "lb", "jo", "kw", "bh", "qa", "ae", "om", "ye", "ps", "eg", "sd", "ke", "ug", "et", "rw", "mg", "ng", "cm", "bj", "ml", "sn", "ci", "ua", "cu", "kurdistan"):
            flag = self.client.get("/static/portal/flags/4x3/" + code + ".svg")
            self.assertEqual(flag.status_code, 200, code)
            flag.close()
        gov = Path("static/portal/governorates-ui.js").read_text(encoding="utf-8")
        self.assertIn("kurdistan.svg", gov)
        self.assertIn("Kurdistan flag", gov)
        ops = self.client.get("/admin/ops")
        self.assertEqual(ops.status_code, 200)
        ops_html = ops.get_data(as_text=True)
        self.assertIn("Daily picture", ops_html)
        self.assertIn("/admin/global", ops_html)
        css_response = self.client.get("/static/portal/global.css")
        css = css_response.get_data(as_text=True)
        css_response.close()
        self.assertIn("#00B050", css)
        self.assertIn("#FFC000", css)
        self.assertIn("#FF0000", css)
        self.assertIn("#000000", css)
        self.assertIn("#4A5560", css)
        self.assertIn("grid-template-columns: 1fr", css)

    def test_existing_snapshot_without_global_still_renders_not_rated(self):
        created = self._ingest(
            {
                "mode": "replace",
                "as_of": "2027-01-02T08:00:00Z",
                "areas": {"syria": {"rating": "High", "headlines": [{"title": "Fixture headline", "detail": "Fixture", "source": "Fixture notes"}]}},
            }
        )
        self.assertEqual(created.status_code, 200, created.get_data(as_text=True))
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/admin/ops?tenant=emerald").get_json()
        self.assertTrue(payload["ok"])
        self.assertIn(payload["snapshot"]["areas"]["syria"]["rating"], {"High", "HIGH"})
        countries = {item["id"]: item for item in payload["global"]["countries"]}
        self.assertEqual(countries["syria"]["rating"], "HIGH")
        self.assertEqual(countries["jordan"]["rating_label"], "Not rated")
        self.assertEqual(countries["gaza"]["rating_label"], "Not rated")
        self.assertEqual(countries["westbank"]["rating_label"], "Not rated")
        self.assertEqual(countries["jordan"]["movement_label"], "—")
        self.assertEqual(len(countries), 30)

    def test_global_fields_merge_without_breaking_existing_push(self):
        first = self._ingest(FIXTURE)
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        second = self._ingest({"mode": "merge", "area": "syria", "rating": "MEDIUM"})
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        stored = portal_store.get_ops_snapshot("emerald")
        self.assertEqual(stored["areas"]["syria"]["rating"], "MEDIUM")
        self.assertEqual(stored["global"]["countries"]["jordan"]["rating"], "MEDIUM")
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/admin/global?tenant=emerald").get_json()
        countries = {item["id"]: item for item in payload["global"]["countries"]}
        self.assertEqual(countries["jordan"]["movement"], "Controlled movement")
        self.assertEqual(countries["jordan"]["killed_label"], "0")
        self.assertTrue(countries["jordan"]["changed_today"])
        self.assertEqual(countries["gaza"]["rating"], "EXTREME")
        self.assertEqual(payload["global"]["advisory_changes"][0]["body"], "US")
        self.assertEqual(len(payload["global"]["verified_alerts"]), 1)
        self.assertEqual(len(payload["global"]["unverified_alerts"]), 1)
        self.assertEqual(payload["global"]["source_health"][0]["source"], "US State Department")
        self.assertIn("UK", payload["global"]["source_health"][0]["last_checked_uk"])

    def test_feature_flag_hides_page_and_api(self):
        os.environ["EMERALD_GLOBAL_VIEW"] = "0"
        self.addCleanup(lambda: os.environ.pop("EMERALD_GLOBAL_VIEW", None))
        self.assertFalse(portal_global.enabled())
        self._login("dawn@example.test", "admin-test-password")
        self.assertEqual(self.client.get("/admin/global").status_code, 404)
        self.assertEqual(self.client.get("/portal/api/admin/global").status_code, 404)
        self.assertEqual(self.client.get("/admin/ops").status_code, 200)

    def test_client_pages_do_not_link_to_global_view(self):
        for path in ("/operations", "/portal/emerald"):
            page = self.client.get(path, follow_redirects=False)
            body = page.get_data(as_text=True)
            self.assertNotIn("/admin/global", body)


if __name__ == "__main__":
    unittest.main()
