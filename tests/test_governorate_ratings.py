"""Approved Syria governorate ratings stay consistent across every reader."""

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
import portal_store

KEY = {"Authorization": "Bearer portal-test-api-key"}
TRA_REV_32 = {
    "governorate": "Aleppo",
    "rating": "HIGH",
    "reference": "ESS-TRA-SYR-001 Rev 3.2",
    "effective_date": "2026-12-31",
}


class GovernorateRatingTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        portal_store.reset_for_tests(Path(self._tmpdir.name))
        portal_auth.seed_accounts()
        portal_ops.clear_live_cache()
        app_module.app.testing = True
        app_module.app.secret_key = "portal-test-session-secret"
        self.client = app_module.app.test_client()

    def _post(self, url, body=None, headers=KEY):
        return self.client.post(url, data=json.dumps(body or {}), content_type="application/json", headers=headers)

    def _login(self):
        self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/operations"},
        )

    def _aleppo(self, area):
        governorate = ((area.get("governorates") or {}).get("aleppo") or {}).get("rating")
        ratings = next(
            (row.get("rating") for row in (area.get("ratings") or []) if str(row.get("place") or "").lower() == "aleppo"),
            None,
        )
        return governorate, ratings

    def _seed_mismatch(self):
        snapshot = self._post(
            "/api/v1/ops-snapshot",
            {
                "mode": "replace",
                "as_of": "2026-12-28T06:00:00Z",
                "areas": {
                    "syria": {
                        "rating": "HIGH",
                        "ratings": [{"place": "Aleppo", "rating": "MODERATE", "source": "28 Dec daily brief"}],
                        "headlines": [{"title": "Example 28 Dec brief", "detail": "Desk snapshot", "source": "Daily brief"}],
                    }
                },
            },
        )
        self.assertEqual(snapshot.status_code, 200, snapshot.get_data(as_text=True))
        room = self._post(
            "/api/v1/ops-room",
            {
                "mode": "merge",
                "as_of": "2026-12-31T08:00:00Z",
                "areas": {
                    "syria": {
                        "updated_at": "2026-12-31T08:00:00Z",
                        "headlines": [{"title": "Example TRA revision note", "detail": "Ops room picture", "source": "TRA"}],
                        "governorates": {"aleppo": {"rating": "MEDIUM", "incident_count": 6}},
                    }
                },
            },
        )
        self.assertEqual(room.status_code, 200, room.get_data(as_text=True))
        approved = self._post("/api/v1/ops-room/governorate-ratings", TRA_REV_32)
        self.assertEqual(approved.status_code, 200, approved.get_data(as_text=True))

    def test_admin_feed_matches_approved_aleppo_rating(self):
        self._seed_mismatch()
        self._login()
        operations = self.client.get("/portal/api/operations").get_json()["area_data"]["syria"]
        admin = self.client.get("/portal/api/admin/ops?tenant=emerald").get_json()
        listed = self.client.get("/api/v1/ops-room/governorate-ratings", headers=KEY).get_json()
        self.assertEqual(self._aleppo(operations), ("HIGH", "HIGH"))
        self.assertEqual(self._aleppo(admin["snapshot"]["areas"]["syria"]), ("HIGH", "HIGH"))
        self.assertEqual(self._aleppo(admin["area_data"]["syria"]), ("HIGH", "HIGH"))
        aleppo = next(row for row in listed["ratings"] if row["governorate"] == "aleppo")
        self.assertEqual(aleppo["rating"], "HIGH")
        self.assertEqual(aleppo["reference"], "ESS-TRA-SYR-001 Rev 3.2")
        self.assertEqual(aleppo["effective_date"], "2026-12-31")
        self.assertEqual(aleppo["rating_source"], "ESS-TRA-SYR-001 Rev 3.2, 31 Dec 2026")
        self.assertEqual(operations["governorates"]["aleppo"]["incident_count"], 6)

    def test_desk_snapshot_and_ops_room_merge_cannot_change_rating(self):
        self._seed_mismatch()
        later = self._post(
            "/api/v1/ops-snapshot",
            {
                "mode": "merge",
                "as_of": "2027-01-01T04:00:00Z",
                "areas": {
                    "syria": {
                        "ratings": [{"place": "Aleppo", "rating": "MODERATE", "source": "1 Jan daily brief"}],
                        "headlines": [{"title": "Example 1 Jan brief", "detail": "Later desk snapshot", "source": "Daily brief"}],
                    }
                },
            },
        )
        self.assertEqual(later.status_code, 200, later.get_data(as_text=True))
        merge = self._post(
            "/api/v1/ops-room",
            {"mode": "merge", "areas": {"syria": {"governorates": {"aleppo": {"rating": "MEDIUM", "period": "29 Dec to 4 Jan"}}}}},
        )
        self.assertEqual(merge.status_code, 200, merge.get_data(as_text=True))
        self._login()
        operations = self.client.get("/portal/api/operations").get_json()["area_data"]["syria"]
        admin = self.client.get("/portal/api/admin/ops?tenant=emerald").get_json()
        self.assertEqual(operations["governorates"]["aleppo"]["rating"], "HIGH")
        self.assertEqual(operations["governorates"]["aleppo"]["period"], "29 Dec to 4 Jan")
        self.assertEqual(self._aleppo(admin["area_data"]["syria"])[0], "HIGH")
        stored = portal_store.get_ops_snapshot("emerald")
        self.assertEqual(stored["areas"]["syria"]["ratings"][0]["rating"], "MODERATE")

    def test_approved_update_can_raise_and_lower(self):
        first = self._post(
            "/api/v1/ops-room/governorate-ratings",
            {
                "governorate": "Aleppo",
                "rating": "MEDIUM",
                "reference": "ESS-TRA-SYR-001 Rev 3.1",
                "effective_date": "2026-12-20",
            },
        )
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        raised = self._post("/api/v1/ops-room/governorate-ratings", TRA_REV_32)
        self.assertEqual(raised.status_code, 200, raised.get_data(as_text=True))
        lowered = self._post(
            "/api/v1/ops-room/governorate-ratings",
            {
                "governorate": "Aleppo",
                "rating": "MEDIUM",
                "reference": "ESS-TRA-SYR-001 Rev 3.3",
                "effective_date": "2027-01-07",
            },
        )
        self.assertEqual(lowered.status_code, 200, lowered.get_data(as_text=True))
        self._login()
        operations = self.client.get("/portal/api/operations").get_json()["area_data"]["syria"]
        admin = self.client.get("/portal/api/admin/ops?tenant=emerald").get_json()
        self.assertEqual(operations["governorates"]["aleppo"]["rating"], "MEDIUM")
        self.assertEqual(operations["governorates"]["aleppo"]["rating_source"], "ESS-TRA-SYR-001 Rev 3.3, 7 Jan 2027")
        self.assertEqual(admin["area_data"]["syria"]["governorates"]["aleppo"]["rating"], "MEDIUM")
        history = self.client.get("/api/v1/ops-room/governorate-ratings?governorate=aleppo", headers=KEY).get_json()["history"]
        self.assertEqual([row["rating"] for row in history[:3]], ["MEDIUM", "HIGH", "MEDIUM"])

    def test_rating_update_requires_revision_and_api_key(self):
        missing_ref = self._post(
            "/api/v1/ops-room/governorate-ratings",
            {"governorate": "Aleppo", "rating": "HIGH", "effective_date": "2026-12-31"},
        )
        self.assertEqual(missing_ref.status_code, 400)
        missing_date = self._post(
            "/api/v1/ops-room/governorate-ratings",
            {"governorate": "Aleppo", "rating": "HIGH", "reference": "ESS-TRA-SYR-001 Rev 3.2"},
        )
        self.assertEqual(missing_date.status_code, 400)
        denied = self._post("/api/v1/ops-room/governorate-ratings", TRA_REV_32, headers={})
        self.assertEqual(denied.status_code, 401)
        self._login()
        session_only = self._post("/api/v1/ops-room/governorate-ratings", TRA_REV_32, headers={})
        self.assertEqual(session_only.status_code, 401)

    def test_baseline_keeps_stored_ops_room_rating_without_rewriting_snapshot(self):
        snapshot = self._post(
            "/api/v1/ops-snapshot",
            {
                "mode": "replace",
                "as_of": "2026-12-28T06:00:00Z",
                "areas": {"syria": {"ratings": [{"place": "Aleppo", "rating": "MODERATE", "source": "28 Dec daily brief"}]}},
            },
        )
        self.assertEqual(snapshot.status_code, 200, snapshot.get_data(as_text=True))
        portal_store.save_ops_room_content(
            "emerald",
            {
                "as_of": "2026-12-31T08:00:00Z",
                "areas": {
                    "syria": {
                        "updated_at": "2026-12-31T08:00:00Z",
                        "headlines": [{"title": "Example TRA revision note", "detail": "Ops room picture", "source": "TRA"}],
                        "governorates": {"aleppo": {"id": "aleppo", "name": "Aleppo", "rating": "HIGH"}},
                    }
                },
            },
        )
        self._login()
        admin = self.client.get("/portal/api/admin/ops?tenant=emerald").get_json()
        self.assertEqual(admin["area_data"]["syria"]["governorates"]["aleppo"]["rating"], "HIGH")
        self.assertEqual(self._aleppo(admin["area_data"]["syria"])[1], "HIGH")
        stored = portal_store.get_ops_snapshot("emerald")
        self.assertEqual(stored["areas"]["syria"]["ratings"][0]["rating"], "MODERATE")


if __name__ == "__main__":
    unittest.main()
