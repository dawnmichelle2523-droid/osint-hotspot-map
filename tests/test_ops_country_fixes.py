"""Ops Room country-page fixes: snapshot overlay, rating notes, and tickers."""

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
os.environ["PORTAL_STORAGE"] = "local"
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY"):
    os.environ.pop(_name, None)

import app as app_module
import portal_auth
import portal_ops
import portal_ops_room
import portal_store

API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}

IVORY_NOTE = (
    "Overall rating for Ivory Coast is MEDIUM. Recent incidents within Ivory Coast were mainly violent crimes, "
    "and no attack by Sahel-based armed groups inside the country was confirmed during the past two weeks. "
    "The northern border zone remains HIGH, so the overall rating for the country stays MEDIUM, consistent with "
    "the existing Ivory Coast assessment on the joint page. International SOS 2027 security rating - MEDIUM. "
    "FCDO - Advises against all travel within 40 km of the borders with Burkina Faso and Mali, to northern Zanzan "
    "and Savanes and to Comoé National Park, and against all but essential travel within 20 km of Liberia."
)


class OpsCountryFixTests(unittest.TestCase):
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

    def _login(self):
        response = self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/operations"},
        )
        self.assertIn(response.status_code, {302, 303})

    def test_snapshot_overlay_keeps_room_judgements_outlook_and_trend(self):
        room = portal_ops_room.merge_content(
            None,
            {
                "mode": "merge",
                "as_of": "2027-01-01T08:00:00Z",
                "areas": {
                    "nigeria": {
                        "rating": "HIGH",
                        "rating_note": "Nigeria room note",
                        "judgements": ["Armed attacks continue in the north."],
                        "outlook": "Election tensions will increase.",
                        "trend_label": "Mapped security incidents by day",
                    },
                    "kenya": {
                        "rating": "HIGH",
                        "judgements": ["Al-Shabaab attacks continue near the border."],
                        "outlook": "The north-east remains the main risk.",
                        "trend_label": "Kenya incidents by day",
                    },
                },
            },
        )
        snapshot = {
            "as_of": "2099-01-01T12:00:00Z",
            "areas": {
                "nigeria": {"rating": "HIGH", "rating_note": "Nigeria snapshot note", "updated_at": "2099-01-01T12:00:00Z"},
                "kenya": {"rating": "HIGH", "updated_at": "2099-01-01T12:00:00Z"},
            },
        }
        merged = portal_ops_room._overlay_snapshot(room, snapshot)
        nigeria = merged["areas"]["nigeria"]
        kenya = merged["areas"]["kenya"]
        self.assertEqual(nigeria["judgements"], ["Armed attacks continue in the north."])
        self.assertEqual(nigeria["outlook"], "Election tensions will increase.")
        self.assertEqual(nigeria["trend_label"], "Mapped security incidents by day")
        self.assertEqual(nigeria["rating_note"], "Nigeria snapshot note")
        self.assertEqual(kenya["judgements"], ["Al-Shabaab attacks continue near the border."])
        self.assertEqual(kenya["outlook"], "The north-east remains the main risk.")
        self.assertEqual(kenya["trend_label"], "Kenya incidents by day")

    def test_rating_note_keeps_at_least_one_thousand_characters(self):
        self.assertGreaterEqual(portal_ops.MAX_RATING_NOTE, 1000)
        self.assertGreater(len(IVORY_NOTE), 600)
        self.assertLessEqual(len(IVORY_NOTE), 1000)
        stored = self.client.post(
            "/api/v1/ops-snapshot",
            data=json.dumps({"mode": "merge", "areas": {"cotedivoire": {"rating": "MEDIUM", "rating_note": IVORY_NOTE}}}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        room = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps({"mode": "merge", "areas": {"cotedivoire": {"rating": "MEDIUM", "rating_note": IVORY_NOTE}}}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(room.status_code, 200, room.get_data(as_text=True))
        self._login()
        payload = self.client.get("/portal/api/operations").get_json()
        note = payload["area_data"]["cotedivoire"]["rating_note"]
        self.assertEqual(note, IVORY_NOTE)
        self.assertGreater(len(note), 600)

    def test_live_tickers_follow_the_country_named_in_the_title(self):
        kenya_item = {
            "title": "Kenya Ends Ebola Outbreak as Africa CDC Commends Response",
            "summary": "Addis Ababa, Ethiopia, 23 December 2026 – Kenya has brought its outbreak to an end.",
            "country": "Ethiopia",
            "place": "Addis Ababa",
            "areas": ["ethiopia", "kenya"],
            "category": "Health",
        }
        drc_item = {
            "title": "Africa CDC and WHO High-Level Joint Mission Supports the DRC Government",
            "summary": "Bunia, Democratic Republic of the Congo, 21 December 2026.",
            "country": "Ethiopia",
            "place": "Ethiopia",
            "areas": ["ethiopia"],
            "category": "Health",
        }
        syria_item = {
            "title": "Weather warning for heavy rain",
            "summary": "Weather warning for heavy rain",
            "country": "Syria",
            "place": "Damascus",
            "areas": ["syria", "me"],
            "category": "Weather",
        }
        aleppo_item = {
            "title": "Heavy rain warning for Aleppo",
            "summary": "Heavy rain warning for Aleppo",
            "country": "Syria",
            "place": "Aleppo",
            "areas": ["syria", "me"],
            "category": "Weather",
        }
        self.assertFalse(portal_ops.live_item_belongs_on_ticker(kenya_item, "ethiopia"))
        self.assertTrue(portal_ops.live_item_belongs_on_ticker(kenya_item, "kenya"))
        self.assertFalse(portal_ops.live_item_belongs_on_ticker(drc_item, "ethiopia"))
        self.assertTrue(portal_ops.live_item_belongs_on_ticker(syria_item, "syria"))
        self.assertTrue(portal_ops.live_item_belongs_on_ticker(syria_item, "me"))
        self.assertTrue(portal_ops.live_item_belongs_on_ticker(aleppo_item, "syria"))
        self.assertFalse(portal_ops.live_item_belongs_on_ticker(aleppo_item, "iraq"))
        hormuz_item = {
            "title": "U.S. Air Force aircraft patrolling the Middle East",
            "summary": "A tanker aircraft refuels a patrol over the Middle East.",
            "country": "Strait of Hormuz",
            "place": "Strait of Hormuz",
            "areas": ["hormuz", "me"],
        }
        self.assertTrue(portal_ops.live_item_belongs_on_ticker(hormuz_item, "hormuz"))
        self.assertTrue(portal_ops.live_item_belongs_on_ticker(hormuz_item, "me"))

        live = {
            "ok": True,
            "events": [],
            "operational": [
                {**kenya_item, "section": "health", "source_name": "Africa CDC", "source_url": "https://example.test/kenya", "timestamp": "2026-12-30T08:00:00Z"},
                {**drc_item, "section": "health", "source_name": "Africa CDC", "source_url": "https://example.test/drc", "timestamp": "2026-12-30T08:00:00Z"},
                {**syria_item, "section": "weather", "source_name": "Example weather", "source_url": "https://example.test/syria", "timestamp": "2026-12-30T08:00:00Z"},
            ],
            "last_polled_at": "2027-01-01T12:00:00Z",
        }
        self._login()
        with patch("portal_ops.stored_live_reported_events", return_value=live):
            payload = self.client.get("/portal/api/operations").get_json()
        ethiopia_health = [item["title"] for item in payload["area_data"]["ethiopia"]["tickers"]["health"]["items"]]
        kenya_health = [item["title"] for item in payload["area_data"]["kenya"]["tickers"]["health"]["items"]]
        syria_weather = [item["title"] for item in payload["area_data"]["syria"]["tickers"]["weather"]["items"]]
        self.assertNotIn(kenya_item["title"], ethiopia_health)
        self.assertNotIn(drc_item["title"], ethiopia_health)
        self.assertIn(kenya_item["title"], kenya_health)
        self.assertIn(syria_item["title"], syria_weather)
