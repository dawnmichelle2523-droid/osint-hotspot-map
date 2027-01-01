"""Operations centre: admin auth, desk snapshot ingest, and dashboard rendering."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

FORBIDDEN_ON_SCREEN = ("Claude", "Mapbox", "Intel Mapper", "Interlink")

FAKE_SNAPSHOT = {
    "mode": "replace",
    "tenant": "emerald",
    "as_of": "2026-12-27T09:00:00Z",
    "snapshot_label": "Fixture snapshot for automated tests",
    "callout": "Fixture callout: Example Province stays High in this test.",
    "areas": {
        "syria": {
            "rating": "High",
            "rating_note": "Fixture rating",
            "ratings": [
                {"place": "Example Province", "rating": "High", "change": "Unchanged", "source": "Fixture Syria notes"}
            ],
            "headlines": [
                {"title": "Fixture headline for Syria", "detail": "A made-up incident used only in tests.", "source": "Fixture Syria notes"}
            ],
            "counts": [
                {"measure": "Fixture incidents", "value": "3", "numeric": 3, "source": "Fixture Syria notes"}
            ],
            "trend": [{"label": "Day 1", "value": 2}, {"label": "Day 2", "value": 3}],
            "pins": [
                {"id": "fx-sy1", "lat": 33.5, "lng": 36.3, "label": "Fixture Town", "detail": "Fixture pin", "kind": "Watch"}
            ],
            "triggers": [
                {"place": "Example Province", "trigger": "Fixture trigger", "status": "Set today"}
            ],
            "air": [
                {"place": "Fixture Airport", "status": "Open", "detail": "Fixture air row"}
            ],
        },
        "dez": {
            "rating": "High",
            "headlines": [
                {"title": "Fixture Deir ez-Zor headline", "detail": "Own-area fixture.", "source": "Fixture DeZ notes"}
            ],
            "pins": [
                {"id": "fx-dz1", "lat": 35.3, "lng": 40.1, "label": "Fixture Deir ez-Zor", "detail": "Fixture pin", "kind": "Watch"}
            ],
        },
    },
    "desks": [
        {
            "desk": "Fixture Syria Desk",
            "produced": "Fixture PDF saved 06:00 UK",
            "outcome": "Sent",
            "detail": "Sent to Fixture Recipient",
            "hold": "No hold",
        }
    ],
    "schedule": [
        {"run": "Fixture desk notes", "when": "Daily, 06:00 UK", "today": "Succeeded"}
    ],
    "platform": {
        "note": "Fixture platform status",
        "sites": [{"site": "example.test", "state": "Ready", "last": "Fixture time", "detail": "Fixture only"}],
    },
}


class OpsDashboardTests(unittest.TestCase):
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

    def _login(self, email: str, password: str, tenant: str = "emerald"):
        return self.client.post(
            "/portal/login",
            data={"email": email, "password": password, "tenant": tenant, "next": "/admin/ops"},
            follow_redirects=False,
        )

    def _ingest(self, payload, key="portal-test-api-key"):
        headers = {"Content-Type": "application/json"}
        if key is not None:
            headers["Authorization"] = f"Bearer {key}"
        return self.client.post("/api/v1/ops-snapshot", data=json.dumps(payload), headers=headers)

    def test_unauthenticated_html_redirects_to_login(self):
        for path in ("/admin/ops", "/admin/dashboard", "/portal/admin/ops"):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 302, path)
            location = page.headers.get("Location", "")
            self.assertIn("/portal/login", location)
            self.assertIn("next=", location)
            self.assertNotIn("Fixture headline", page.get_data(as_text=True))

    def test_unauthenticated_json_is_rejected(self):
        for path in ("/portal/api/admin/ops", "/admin/api/ops"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 401, path)
            payload = response.get_json()
            self.assertFalse(payload["ok"])
            self.assertNotIn("snapshot", payload)

    def test_client_cannot_open_dashboard_or_api(self):
        self._login("client@example.test", "client-test-password")
        page = self.client.get("/admin/ops")
        self.assertEqual(page.status_code, 403)
        api = self.client.get("/portal/api/admin/ops")
        self.assertEqual(api.status_code, 403)

    def test_ingest_requires_api_key(self):
        denied = self._ingest(FAKE_SNAPSHOT, key=None)
        self.assertEqual(denied.status_code, 401)
        wrong = self._ingest(FAKE_SNAPSHOT, key="wrong-key")
        self.assertEqual(wrong.status_code, 401)
        self.assertIsNone(portal_store.get_ops_snapshot("emerald"))

    def test_ingest_replace_and_partial_area_update(self):
        created = self._ingest(FAKE_SNAPSHOT)
        self.assertEqual(created.status_code, 200, created.get_data(as_text=True))
        body = created.get_json()
        self.assertTrue(body["ok"])
        self.assertIn("syria", body["updated_areas"])
        self.assertIn("dez", body["updated_areas"])

        partial = self._ingest(
            {
                "mode": "merge",
                "area": "dez",
                "rating": "Severe",
                "headlines": [
                    {"title": "Updated fixture DeZ headline", "detail": "Partial update", "source": "Fixture DeZ notes"}
                ],
            }
        )
        self.assertEqual(partial.status_code, 200, partial.get_data(as_text=True))
        stored = portal_store.get_ops_snapshot("emerald")
        self.assertEqual(stored["areas"]["dez"]["rating"], "Severe")
        self.assertEqual(stored["areas"]["dez"]["headlines"][0]["title"], "Updated fixture DeZ headline")
        self.assertEqual(stored["areas"]["syria"]["rating"], "High")
        self.assertEqual(stored["areas"]["syria"]["headlines"][0]["title"], "Fixture headline for Syria")
        self.assertEqual(stored["desks"][0]["desk"], "Fixture Syria Desk")

        desks_only = self._ingest(
            {
                "desks": [
                    {
                        "desk": "Fixture Iraq Desk",
                        "produced": "Fixture notes",
                        "outcome": "Archived only",
                        "detail": "Not sent",
                        "hold": "Fixture hold",
                    }
                ]
            }
        )
        self.assertEqual(desks_only.status_code, 200)
        stored = portal_store.get_ops_snapshot("emerald")
        self.assertEqual(stored["desks"][0]["desk"], "Fixture Iraq Desk")
        self.assertEqual(stored["areas"]["syria"]["rating"], "High")
        self.assertEqual(stored["areas"]["dez"]["rating"], "Severe")

    def test_empty_dashboard_says_no_desk_data(self):
        self._login("dawn@example.test", "admin-test-password")
        with patch("portal_ops.stored_live_reported_events", return_value={
            "ok": True,
            "label": "Unverified reported events",
            "message": "Unverified reported events from the live OSINT feed. These are not desk findings.",
            "events": [],
            "count": 0,
            "last_polled_at": "",
            "stale": True,
        }):
            payload = self.client.get("/portal/api/admin/ops").get_json()
        self.assertTrue(payload["ok"])
        self.assertFalse(payload["has_desk_data"])
        self.assertIn("No desk snapshot has been ingested yet", payload["desk_message"])
        self.assertEqual(payload["live"]["label"], "Unverified reported events")

    def test_admin_dashboard_json_uses_ingested_fixture(self):
        self._ingest(FAKE_SNAPSHOT)
        self._login("dawn@example.test", "admin-test-password")
        fake_live = {
            "ok": True,
            "label": "Unverified reported events",
            "message": "Unverified reported events from the live OSINT feed. These are not desk findings.",
            "events": [
                {
                    "id": "live-1",
                    "title": "Fixture live report",
                    "place": "Fixture City",
                    "areas": ["syria", "me"],
                    "lat": 33.51,
                    "lng": 36.29,
                    "layer": "unverified",
                    "label": "Unverified reported event",
                }
            ],
            "count": 1,
            "last_polled_at": "2026-12-27T11:00:00Z",
            "last_polled_at_uk": "27 Dec 2026, 11:00 UK",
            "stale": False,
        }
        with patch("portal_ops.stored_live_reported_events", return_value=fake_live):
            response = self.client.get("/portal/api/admin/ops?tenant=emerald")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["has_desk_data"])
        self.assertEqual(payload["snapshot"]["areas"]["dez"]["name"], "Deir ez-Zor")
        self.assertEqual(payload["snapshot"]["areas"]["syria"]["headlines"][0]["title"], "Fixture headline for Syria")
        self.assertEqual(payload["live"]["events"][0]["layer"], "unverified")
        self.assertIn("generated_at_uk", payload)
        self.assertIn("generated_at_damascus", payload)
        area_ids = [item["id"] for item in payload["areas"]]
        self.assertEqual(area_ids, ["syria", "dez", "me", "iraq", "sudan", "mali", "saudi", "cuba", "lebanon", "uganda", "kenya", "ethiopia", "cameroon", "cotedivoire", "senegal", "madagascar", "egypt", "nigeria", "benin", "rwanda", "ukraine", "iran", "israel", "hormuz"])

    def test_admin_html_dashboard_renders_operations_shell(self):
        self._login("dawn@example.test", "admin-test-password")
        page = self.client.get("/admin/ops")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        for needle in (
            "Operations centre",
            "Daily picture",
            "/static/portal/brand/emerald-georiskglobal-light.webp",
            'alt="Emerald GeoRiskGlobal"',
            "GeoRiskGlobal",
            "United Kingdom",
            "Damascus",
            "Deir ez-Zor",
            "Mali &amp; Côte d'Ivoire",
            "Cuba",
            "Lebanon",
            "Uganda",
            "Kenya",
            "country-chip",
            "🇨🇺",
            "🇱🇧",
            "🇺🇬",
            "🇰🇪",
            "Unverified reported events",
            "Verified desk findings",
            "Full screen",
            "/static/portal/ops.js",
            "/static/portal/ops.css",
            "No desk snapshot has been ingested yet",
        ):
            self.assertIn(needle, html)
        for banned in FORBIDDEN_ON_SCREEN:
            self.assertNotIn(banned, html)
        self.assertNotIn("emerald-solutions-group-logo", html)
        self.assertNotIn("/static/logo-horizontal.png", html)
        self.assertNotIn("logo-emerald", html)
        css = self.client.get("/static/portal/ops.css")
        self.assertEqual(css.status_code, 200)
        css_text = css.get_data(as_text=True)
        css.close()
        self.assertIn("#071A14", css_text)
        self.assertIn("prefers-reduced-motion", css_text)
        js = self.client.get("/static/portal/ops.js")
        self.assertEqual(js.status_code, 200)
        js_text = js.get_data(as_text=True)
        js.close()
        self.assertIn("Europe/London", js_text)
        self.assertIn("Asia/Damascus", js_text)
        self.assertIn("Unverified reported event", js_text)
        self.assertIn('LOW: "#00B050"', js_text)
        self.assertIn('MEDIUM: "#FFC000"', js_text)
        self.assertIn('HIGH: "#FF0000"', js_text)
        self.assertIn('EXTREME: "#000000"', js_text)
        self.assertNotIn("#F0B429", js_text)
        self.assertNotIn("#F07167", js_text)
        for banned in FORBIDDEN_ON_SCREEN:
            self.assertNotIn(banned, css_text)
            self.assertNotIn(banned, js_text)

    def test_dez_live_events_are_classified_as_their_own_area(self):
        areas = portal_ops.classify_live_event(
            {"country": "Syria", "governorate": "Deir ez-Zor", "location_name": "Al-Mayadin"}
        )
        self.assertIn("dez", areas)
        self.assertIn("syria", areas)
        mali = portal_ops.classify_live_event({"country": "Mali", "location_name": "Bamako"})
        self.assertEqual(mali, ["mali"])
        south = portal_ops.classify_live_event(
            {"country": "Sudan", "title": "South Sudan: fixture hunger report", "location_name": "Sudan"}
        )
        self.assertEqual(south, [])

    def test_emerald_host_ops_page_stays_private(self):
        page = self.client.get("/admin/ops", headers={"Host": "emerald-georisk.com"})
        self.assertEqual(page.status_code, 302)
        self.assertIn("/portal/login", page.headers.get("Location", ""))


if __name__ == "__main__":
    unittest.main()
