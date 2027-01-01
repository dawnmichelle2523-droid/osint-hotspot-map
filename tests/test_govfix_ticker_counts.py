"""Ticker dates and governorate incident lists stay consistent."""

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
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY"):
    os.environ.pop(_name, None)

import app as app_module
import portal_auth
import portal_ops
import portal_ops_room
import portal_store

API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}

FICTIONAL_INCIDENTS = [
    {
        "id": "ex-alp-2",
        "date": "2026-12-28",
        "time": "11:15",
        "place": "Example Aleppo district",
        "title": "Example checkpoint stop in Aleppo",
        "detail": "A made-up stop used only in tests.",
        "category": "Security",
        "rating": "HIGH",
        "lat": 36.2021,
        "lng": 37.1343,
        "source_name": "Example desk note",
        "source_url": "https://example.test/aleppo-2",
    },
    {
        "id": "ex-alp-1",
        "date": "2026-12-22",
        "place": "Example Aleppo road",
        "title": "Example roadside find in Aleppo",
        "detail": "A made-up find with no coordinates.",
        "category": "Security",
        "source_name": "Example desk note",
        "source_url": "https://example.test/aleppo-1",
    },
]


class GovfixTickerCountTests(unittest.TestCase):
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
        return self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/operations"},
            follow_redirects=False,
        )

    def _merge(self, payload):
        response = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(payload),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.get_json()

    def test_ticker_helpers_do_not_stringify_headline_objects(self):
        operations = Path("static/portal/operations.js").read_text(encoding="utf-8")
        admin = Path("static/portal/ops.js").read_text(encoding="utf-8")
        band = Path("static/portal/headlines-band.js").read_text(encoding="utf-8")
        self.assertEqual(operations.count("function briefDate("), 1)
        self.assertIn("function deskHeadlineDate(", operations)
        self.assertIn("deskHeadlineDate(item, areaId)", operations)
        self.assertNotIn("date: briefDate(item, areaId)", operations)
        self.assertIn("shortDate", band)
        self.assertIn("EmeraldHeadlineBand.shortDate", admin)
        self.assertIn('typeof value === "object"', operations)
        self.assertIn('typeof value === "object"', admin)

    def test_governorate_incidents_replace_without_changing_national_syria(self):
        self._login()
        self._merge(
            {
                "mode": "merge",
                "areas": {
                    "syria": {
                        "rating": "HIGH",
                        "counts": [{"measure": "Mapped items", "value": "4", "numeric": 4}],
                        "trend": [{"label": "Example day", "value": 4}],
                        "pins": [
                            {
                                "id": "sy-national-1",
                                "label": "Example national pin",
                                "lat": 33.5,
                                "lng": 36.3,
                                "kind": "Security",
                            }
                        ],
                        "places": [{"name": "Aleppo", "rating": "MEDIUM", "count": 11}],
                        "governorates": {
                            "aleppo": {"rating": "MEDIUM"},
                            "homs": {"rating": "HIGH"},
                        },
                    }
                },
            }
        )
        approved = self.client.post(
            "/api/v1/ops-room/governorate-ratings",
            data=json.dumps(
                {
                    "reference": "ESS-TRA-SYR-001 Rev 3.0",
                    "effective_date": "2026-12-21",
                    "ratings": [
                        {"governorate": "aleppo", "rating": "MEDIUM"},
                        {"governorate": "homs", "rating": "HIGH"},
                    ],
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(approved.status_code, 200, approved.get_data(as_text=True))
        before = self.client.get("/portal/api/operations").get_json()["area_data"]["syria"]
        self._merge(
            {
                "mode": "merge",
                "areas": {
                    "syria": {
                        "governorates": {
                            "aleppo": {
                                "period": "22 to 28 Dec",
                                "incidents": FICTIONAL_INCIDENTS,
                            }
                        }
                    }
                },
            }
        )
        syria = self.client.get("/portal/api/operations").get_json()["area_data"]["syria"]
        aleppo = syria["governorates"]["aleppo"]
        self.assertEqual(aleppo["rating"], "MEDIUM")
        self.assertEqual(aleppo["period"], "22 to 28 Dec")
        self.assertEqual([item["id"] for item in aleppo["incidents"]], ["ex-alp-2", "ex-alp-1"])
        self.assertEqual(aleppo["incidents"][0]["time"], "11.15")
        self.assertNotIn("lat", aleppo["incidents"][1])
        self.assertEqual(syria["governorates"]["homs"]["rating"], "HIGH")
        self.assertNotIn("incidents", syria["governorates"]["homs"])
        self.assertEqual(syria["pins"], before["pins"])
        self.assertEqual(syria["counts"], before["counts"])
        self.assertEqual(syria["trend"], before["trend"])
        self.assertEqual(syria["places"][0]["count"], 11)

        self._merge(
            {
                "mode": "merge",
                "areas": {
                    "syria": {
                        "governorates": {
                            "aleppo": {
                                "period": "22 to 28 Dec",
                                "incidents": [FICTIONAL_INCIDENTS[0]],
                            }
                        }
                    }
                },
            }
        )
        replaced = self.client.get("/portal/api/operations").get_json()["area_data"]["syria"]["governorates"]["aleppo"]
        self.assertEqual([item["id"] for item in replaced["incidents"]], ["ex-alp-2"])
        self.assertEqual(replaced["rating"], "MEDIUM")

        admin = self.client.get("/portal/api/admin/ops?tenant=emerald").get_json()
        admin_aleppo = admin["snapshot"]["areas"]["syria"]["governorates"]["aleppo"]
        self.assertEqual([item["id"] for item in admin_aleppo["incidents"]], ["ex-alp-2"])
        self.assertEqual(admin["snapshot"]["areas"]["syria"]["governorate_pins"][0]["id"], "sy-national-1")

        operations = Path("static/portal/operations.js").read_text(encoding="utf-8")
        admin_js = Path("static/portal/ops.js").read_text(encoding="utf-8")
        ui = Path("static/portal/governorates-ui.js").read_text(encoding="utf-8")
        self.assertIn("listedIncidents", operations)
        self.assertIn("listedIncidents", admin_js)
        self.assertIn("gridHtml", operations)
        self.assertIn("gridHtml", admin_js)
        self.assertIn("tileCount", ui)
        self.assertNotIn("filedCount", operations)
        self.assertNotIn("filedCount", admin_js)
        self.assertIn('governorateId === "deir-ez-zor"', ui)

    def test_governorate_incident_limits_are_enforced(self):
        too_many = [
            {
                "id": f"ex-{index}",
                "date": "2026-12-28",
                "title": f"Example incident {index}",
                "category": "Security",
            }
            for index in range(portal_ops_room.MAX_GOVERNORATE_INCIDENTS + 1)
        ]
        response = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {"syria": {"governorates": {"quneitra": {"incidents": too_many}}}},
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("at most", response.get_json()["message"])


if __name__ == "__main__":
    unittest.main()
