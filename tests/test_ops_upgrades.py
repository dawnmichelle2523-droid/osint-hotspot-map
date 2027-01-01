"""Operations-room upgrades: executive strip, client homes, journey, flash alerts."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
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
import portal_ops_home
import portal_store

API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}


class OpsUpgradeTests(unittest.TestCase):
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

    def _create_viewer(self, email: str = "linked@example.test"):
        return self.client.post(
            "/api/v1/viewers",
            data=json.dumps({"email": email, "display_name": "Linked viewer", "send_email": False}),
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

    def test_executive_counts_history_and_tripwires(self):
        first = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "replace",
                    "areas": {
                        "syria": {"rating": "HIGH", "triggers": [{"place": "Border post", "trigger": "Crossing closed to civilian traffic", "status": "Active"}]},
                        "sudan": {"rating": "EXTREME"},
                        "cuba": {"rating": "MEDIUM"},
                        "uganda": {"rating": "LOW"},
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        changed = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps({"mode": "merge", "areas": {"syria": {"rating": "EXTREME", "rating_note": "Example change"}}}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(changed.status_code, 200, changed.get_data(as_text=True))
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/operations").get_json()
        executive = payload["executive"]
        self.assertEqual(executive["counts"]["EXTREME"], 2)
        # Cuba is MEDIUM. Ivory Coast, Madagascar, Egypt and Benin keep their approved MEDIUM defaults.
        self.assertEqual(executive["counts"]["MEDIUM"], 5)
        # Uganda is stored as LOW. Senegal and Rwanda keep their approved LOW defaults.
        self.assertEqual(executive["counts"]["LOW"], 3)
        self.assertGreaterEqual(executive["change_count"], 1)
        self.assertEqual(executive["tripwire_count"], 1)
        self.assertEqual(payload["area_data"]["syria"]["rating"], "EXTREME")
        history = payload["area_data"]["syria"]["rating_history"]
        self.assertTrue(any(item.get("previous") == "HIGH" and item.get("rating") == "EXTREME" for item in history))

    def test_daily_change_marker_uses_stored_counts_only(self):
        empty = portal_ops_home.change_marker({})
        self.assertEqual(empty["marker"], "")
        marker = portal_ops_home.change_marker(
            {"daily_counts": [{"label": "d1", "value": 2}, {"label": "d2", "value": 2}, {"label": "d3", "value": 8}]}
        )
        self.assertEqual(marker["marker"], "up")
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "iraq": {
                            "rating": "HIGH",
                            "daily_counts": [
                                {"label": "22 Dec", "value": 4},
                                {"label": "23 Dec", "value": 4},
                                {"label": "24 Dec", "value": 1},
                            ],
                        }
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/operations").get_json()
        self.assertEqual(payload["area_data"]["iraq"]["change"]["marker"], "down")
        self.assertEqual(payload["area_data"]["cuba"]["change"]["marker"], "")
        self.assertEqual(payload["area_data"]["cuba"]["change"]["label"], "Daily brief not yet issued")
        self.assertFalse(payload["area_data"]["cuba"]["latest_pdf"]["daily_issued"])
        self.assertEqual(payload["area_data"]["cuba"]["latest_pdf"]["label"], "Daily brief not yet issued")

    def test_journey_flash_and_freshness_fields(self):
        stale = (datetime.now(timezone.utc) - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "lebanon": {
                            "rating": "HIGH",
                            "updated_at": stale,
                            "journey": {
                                "primary_airport": "Example Airport",
                                "notam_status": "Open",
                                "route_risk": "HIGH",
                                "route_detail": "Example airport to site route.",
                                "hospitals": [{"name": "Example Trauma Hospital", "distance": "12 km"}],
                                "emergency_contacts": [{"label": "Desk line", "phone": "000", "hours": "24-hour"}],
                            },
                            "sites": [{"name": "Example site", "place": "Example district"}],
                        }
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        alert = self.client.post(
            "/api/v1/ops-room/flash-alerts",
            data=json.dumps(
                {
                    "id": "flash-1",
                    "title": "Example flash alert",
                    "detail": "Fictional pinned alert for tests.",
                    "area": "lebanon",
                    "severity": "EXTREME",
                    "update": "Example first update",
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(alert.status_code, 200, alert.get_data(as_text=True))
        resolved = self.client.post(
            "/api/v1/ops-room/flash-alerts",
            data=json.dumps({"id": "flash-1", "title": "Example flash alert", "status": "resolved", "update": "Example resolved"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(resolved.status_code, 200, resolved.get_data(as_text=True))
        denied = self.client.post("/api/v1/ops-room/flash-alerts", json={"title": "Nope"})
        self.assertEqual(denied.status_code, 401)
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/operations").get_json()
        lebanon = payload["area_data"]["lebanon"]
        self.assertEqual(lebanon["journey"]["primary_airport"], "Example Airport")
        self.assertEqual(lebanon["sites"][0]["name"], "Example site")
        self.assertTrue(lebanon["freshness"]["desk_stale"])
        self.assertIn("Desk verified", lebanon["freshness"]["desk_verified_label"])
        flash = payload["flash_alerts"][0]
        self.assertEqual(flash["id"], "flash-1")
        self.assertEqual(flash["status"], "resolved")
        self.assertGreaterEqual(len(flash["updates"]), 2)
        page = self.client.get("/operations").get_data(as_text=True)
        self.assertIn("Back to all countries", page)
        self.assertIn('id="home-screen"', page)
        self.assertIn('id="country-screen"', page)
        self.assertIn('id="section-rings"', page)
        self.assertIn('id="country-pdf-btn"', page)
        admin = self.client.get("/admin/ops").get_data(as_text=True)
        self.assertIn('id="ops-home"', admin)
        self.assertIn("Back to all countries", admin)
        dash = self.client.get("/portal/api/admin/ops").get_json()
        self.assertIn("executive", dash)
        self.assertIn("flash_alerts", dash)

    def _upload_pdf(self, title: str, region: str, doc_type: str, client: str = ""):
        data = {
            "title": title,
            "region": region,
            "doc_type": doc_type,
            "document_date": "2026-12-28",
            "file": (__import__("io").BytesIO(b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"), title.replace(" ", "-") + ".pdf"),
        }
        if client:
            data["client"] = client
        uploaded = self.client.post("/api/v1/library", data=data, headers=API_HEADERS)
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        return uploaded.get_json()["document"]

    def test_client_home_features_daily_briefs_and_forecast(self):
        self.client.post(
            "/api/v1/ops-room/clients",
            data=json.dumps({"name": "Example Client", "entity": "Emerald Solutions Group", "areas": ["Syria", "Deir ez-Zor"]}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self._upload_pdf("Example Syria Daily Brief", "Syria", "daily")
        self._upload_pdf("Example Deir ez-Zor Daily Brief", "Deir ez-Zor", "daily")
        self._upload_pdf("Example Client weekly forecast", "Syria", "forecast", client="Example Client")
        self._upload_pdf("Example Cuba weekly", "Cuba", "weekly")
        created = self._create_viewer("feature@example.test").get_json()
        self.client.post(
            "/api/v1/ops-room/viewer-clients",
            data=json.dumps({"email": "feature@example.test", "client_slug": "example-client"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self._set_password(created["set_password_url"])
        self._login("feature@example.test", "viewer-test-password")
        payload = self.client.get("/portal/api/operations").get_json()
        featured = payload.get("featured_reports") or []
        headings = [item.get("heading") for item in featured]
        self.assertIn("Syria Daily Brief", headings)
        self.assertIn("Deir ez-Zor Daily Brief", headings)
        self.assertTrue(any(item.get("feature") == "forecast" for item in featured))
        self.assertTrue(all(item.get("open_path") for item in featured))
        cuba = self.client.get("/portal/api/operations?client=example-client")
        # linked viewer cannot switch, cuba stays hidden
        self.assertNotIn("cuba", payload["area_data"])

    def test_viewer_client_mapping_scopes_home(self):
        clients = self.client.post(
            "/api/v1/ops-room/clients",
            data=json.dumps(
                {
                    "clients": [
                        {"name": "Example Client", "entity": "Emerald Solutions Group", "areas": ["Cuba"]},
                        {"name": "Other Client", "entity": "Emerald Solutions Group", "areas": ["Iraq"]},
                    ]
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(clients.status_code, 200, clients.get_data(as_text=True))
        created = self._create_viewer().get_json()
        self.assertFalse(created.get("email_sent"))
        mapped = self.client.post(
            "/api/v1/ops-room/viewer-clients",
            data=json.dumps({"email": "linked@example.test", "client_slug": "example-client"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(mapped.status_code, 200, mapped.get_data(as_text=True))
        self._set_password(created["set_password_url"])
        self._login("linked@example.test", "viewer-test-password")
        payload = self.client.get("/portal/api/operations").get_json()
        self.assertEqual(payload["viewer"]["home"], "client")
        self.assertEqual(payload["viewer"]["client_slug"], "example-client")
        self.assertEqual(payload["viewer"]["area_ids"], ["cuba"])
        self.assertIn("cuba", payload["area_data"])
        self.assertNotIn("iraq", payload["area_data"])
        self.assertEqual(payload["area_data"]["cuba"]["latest_pdf"]["label"], "Daily brief not yet issued")
        denied = self.client.get("/portal/api/operations/clients/other-client")
        self.assertEqual(denied.status_code, 403)
        listing = self.client.get("/api/v1/ops-room/viewer-clients", headers=API_HEADERS).get_json()
        self.assertEqual(listing["mappings"][0]["client_slug"], "example-client")

        operator = self._create_viewer("operator@example.test").get_json()
        self._set_password(operator["set_password_url"])
        self.client.get("/portal/logout")
        self._login("operator@example.test", "viewer-test-password")
        full = self.client.get("/portal/api/operations").get_json()
        self.assertTrue(full["viewer"]["operator"])
        self.assertTrue(full["viewer"]["can_switch"])
        switched = self.client.get("/portal/api/operations?client=example-client").get_json()
        self.assertEqual(switched["viewer"]["client_slug"], "example-client")
        self.assertEqual(switched["viewer"]["area_ids"], ["cuba"])

    def test_placeholder_tripwires_are_ignored(self):
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "replace",
                    "areas": {
                        "syria": {
                            "rating": "HIGH",
                            "triggers": [{"place": "Example", "trigger": "Example tripwire", "status": "Active"}],
                        }
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/operations").get_json()
        self.assertEqual(payload["executive"]["tripwire_count"], 0)
        self.assertEqual(payload["executive"]["tripwires"], [])
        page = self.client.get("/operations").get_data(as_text=True)
        self.assertNotIn("Example tripwire", page)

    def test_report_aliases_match_live_region_keys(self):
        cases = {
            "me": "me",
            "iraq": "iraq",
            "sudan": "sudan",
            "mali": "mali",
            "saudi": "ksa",
            "dez": "dez",
        }
        for area_id, region in cases.items():
            self._upload_pdf("Daily " + area_id, region, "daily")
        self._upload_pdf("Saudi alias daily", "saudi", "daily")
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/operations").get_json()
        for area_id in cases:
            latest = payload["area_data"][area_id]["latest_pdf"]
            self.assertTrue(latest["daily_issued"], area_id)
            self.assertTrue(latest["open_path"], area_id)
            self.assertNotEqual(latest["label"], "Daily brief not yet issued")
        self.assertTrue(portal_ops_home.document_matches_area({"region": "Middle East"}, "me"))
        self.assertTrue(portal_ops_home.document_matches_area({"region": "Saudi Arabia"}, "saudi"))
        self.assertTrue(portal_ops_home.document_matches_area({"region": "Mali & Côte d'Ivoire"}, "mali"))

    def test_live_feed_time_uses_snapshot_when_poll_stamp_missing(self):
        freshness = portal_ops_home.area_freshness(
            {"updated_at": "2026-12-28T20:10:08Z"},
            {"last_polled_at": "", "summaries": {"updated_at": "2026-12-28T20:56:55Z"}},
            area_id="iraq",
        )
        self.assertEqual(freshness["live_feed_uk"], "20:56 UK")
        self.assertEqual(freshness["desk_verified_uk"], "20:10 UK")
        built = portal_ops._live_map_stamp({"last_polled_at": None, "summaries": {"updated_at": "2026-12-28T20:56:55Z"}})
        self.assertEqual(built, "2026-12-28T20:56:55Z")

    def test_operations_payload_does_not_rebuild_live_feeds(self):
        self._login("dawn@example.test", "admin-test-password")
        with patch("serve_map.data_response", side_effect=AssertionError("live rebuild blocked the first screen")):
            response = self.client.get("/portal/api/operations")
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertTrue(response.get_json()["ok"])
        denied = self.client.get("/portal/logout")
        self.assertIn(denied.status_code, {302, 200})
        anonymous = self.client.get("/portal/api/operations/live")
        self.assertEqual(anonymous.status_code, 401)

    def test_country_tiles_use_cloth_flags_and_inline_rating(self):
        self._login("dawn@example.test", "admin-test-password")
        js_response = self.client.get("/static/portal/operations.js")
        ops_response = self.client.get("/static/portal/ops.js")
        css_response = self.client.get("/static/portal/operations.css")
        js = js_response.get_data(as_text=True)
        ops_js = ops_response.get_data(as_text=True)
        css = css_response.get_data(as_text=True)
        js_response.close()
        ops_response.close()
        css_response.close()
        for source in (js, ops_js):
            self.assertIn("/static/portal/flags/", source)
            self.assertIn(".webp", source)
            self.assertIn("mlci", source)
            self.assertIn('loading="lazy"', source)
            self.assertIn("tile-rating", source)
            self.assertIn("Not rated", source)
            tile_fn = source[source.find("function renderCountryRings"):source.find("function renderExecStrip")]
            self.assertLess(tile_fn.find("tile-media"), tile_fn.find("cname"))
            self.assertLess(tile_fn.find("cname"), tile_fn.find("risk-level"))
            self.assertLess(tile_fn.find("risk-level"), tile_fn.find("riskGraphHtml"))
            self.assertLess(tile_fn.find("riskGraphHtml"), tile_fn.find("tile-open"))
            self.assertIn('src="/static/portal/flags/', source)
            self.assertIn(".svg", source)
        self.assertIn("flex-wrap:nowrap", css.replace(" ", ""))
        self.assertIn("white-space:nowrap", css.replace(" ", ""))
        ivory = self.client.get("/static/portal/ivory.css")
        ivory_css = ivory.get_data(as_text=True)
        ivory.close()
        self.assertIn("#f6f3ec", ivory_css)
        self.assertIn("Playfair Display", ivory_css)
        self.assertIn("aspect-ratio:4/5", ivory_css.replace(" ", ""))
        self.assertIn("justify-content:space-between", ivory_css.replace(" ", ""))
        for font_name in (
            "inter-latin-400.woff2",
            "inter-latin-500.woff2",
            "playfair-display-latin-500.woff2",
            "OFL-Inter.txt",
            "OFL-Playfair-Display.txt",
        ):
            font = self.client.get("/static/portal/fonts/" + font_name)
            self.assertEqual(font.status_code, 200, font_name)
            font.close()
        for code in ("sy", "iq", "sd", "mlci", "sa", "cu", "lb", "ug"):
            full = self.client.get("/static/portal/flags/" + code + ".webp")
            small = self.client.get("/static/portal/flags/" + code + "-sm.webp")
            self.assertEqual(full.status_code, 200, code)
            self.assertEqual(small.status_code, 200, code)
            self.assertLessEqual(len(full.get_data()), 60 * 1024, code)
            self.assertLessEqual(len(small.get_data()), 60 * 1024, code)
            full.close()
            small.close()
        svg = self.client.get("/static/portal/flags/sy.svg")
        self.assertEqual(svg.status_code, 200)
        svg.close()
