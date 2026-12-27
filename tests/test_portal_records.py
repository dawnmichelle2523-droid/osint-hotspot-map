"""Record-only sent items and distribution lists: storage, auth, and isolation."""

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
import portal_records
import portal_store

SAMPLE_RECORDS = {
    "tenant": "emerald",
    "sent_items": [
        {
            "item": "Syria Daily Brief",
            "document": "Example Brief 1 Jan 2027.pdf",
            "region": "Syria",
            "tier": "Daily Brief",
            "sender": "Example Desk <desk@example.com>",
            "subject": "",
            "note": "Optional note",
            "sends": [
                {
                    "sent_at": "2027-01-01T06:30:00Z",
                    "to": [
                        {
                            "name": "Alex Example",
                            "email": "alex@example.com",
                            "organisation": "Example Org",
                            "note": "Optional note",
                        }
                    ],
                    "cc": [
                        {
                            "name": "Sam Sample",
                            "email": "sam@example.com",
                            "organisation": "Sample Ltd",
                        }
                    ],
                },
                {
                    "sent_at": "2027-01-01T09:00:00Z",
                    "to": [
                        {
                            "name": "Sam Sample",
                            "email": "sam@example.com",
                            "organisation": "Sample Ltd",
                        }
                    ],
                    "cc": [],
                },
            ],
        }
    ],
    "distribution_lists": [
        {
            "list": "Syria Daily Brief",
            "status": "Active",
            "rule": "Daily, each recipient in a separate email",
            "sender": "Example Desk <desk@example.com>",
            "bcc": "copy@example.com",
            "to": [
                {
                    "name": "Alex Example",
                    "email": "alex@example.com",
                    "organisation": "Example Org",
                    "note": "Optional note",
                }
            ],
            "cc": [
                {
                    "name": "Sam Sample",
                    "email": "sam@example.com",
                    "organisation": "Sample Ltd",
                }
            ],
        }
    ],
}

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
API_HEADERS = {
    "Authorization": "Bearer portal-test-api-key",
    "Content-Type": "application/json",
}


class PortalRecordsTests(unittest.TestCase):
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
        portal_store.upsert_subscriber(
            tenant="emerald",
            email="desk@example.test",
            name="Desk Recipient",
            regions=["Syria"],
            tiers=["Daily Brief"],
            active=True,
        )

    def _login(self, email: str, password: str, tenant: str = "emerald"):
        return self.client.post(
            "/portal/login",
            data={"email": email, "password": password, "tenant": tenant, "next": "/admin/reports"},
            follow_redirects=False,
        )

    def _write(self, payload=None, key="portal-test-api-key", path="/api/v1/portal-records"):
        headers = {"Content-Type": "application/json"}
        if key is not None:
            headers["Authorization"] = f"Bearer {key}"
        return self.client.post(path, data=json.dumps(payload if payload is not None else SAMPLE_RECORDS), headers=headers)

    def test_write_requires_api_key(self):
        denied = self._write(key=None)
        self.assertEqual(denied.status_code, 401)
        wrong = self._write(key="wrong-key")
        self.assertEqual(wrong.status_code, 401)
        self.assertIsNone(portal_store.get_portal_records("emerald"))

    def test_admin_session_cannot_write_without_api_key(self):
        self._login("dawn@example.test", "admin-test-password")
        response = self.client.post(
            "/api/v1/portal-records",
            data=json.dumps(SAMPLE_RECORDS),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertIsNone(portal_store.get_portal_records("emerald"))

    def test_unauthenticated_read_is_rejected(self):
        for path in ("/api/v1/portal-records", "/api/v1/records", "/portal/api/admin/records"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 401, path)
            self.assertNotIn("alex@example.com", response.get_data(as_text=True))

    def test_client_cannot_read_records(self):
        self._write()
        self._login("client@example.test", "client-test-password")
        response = self.client.get("/portal/api/admin/records")
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("alex@example.com", response.get_data(as_text=True))
        library = self.client.get("/portal/api/reports?tenant=emerald")
        self.assertEqual(library.status_code, 200)
        body = library.get_data(as_text=True)
        self.assertNotIn("alex@example.com", body)
        self.assertNotIn("sent_items", body)
        self.assertNotIn("distribution_lists", body)
        page = self.client.get("/portal/emerald")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertNotIn("alex@example.com", html)
        self.assertNotIn("Records only", html)

    def test_api_key_can_write_replace_and_read_sample_shape(self):
        created = self._write()
        self.assertEqual(created.status_code, 200, created.get_data(as_text=True))
        body = created.get_json()
        self.assertTrue(body["ok"])
        self.assertTrue(body["record_only"])
        self.assertEqual(body["sent_items"][0]["document"], "Example Brief 1 Jan 2027.pdf")
        self.assertEqual(body["sent_items"][0]["sender"], "Example Desk <desk@example.com>")
        self.assertEqual(body["sent_items"][0]["sends"][0]["to"][0]["email"], "alex@example.com")
        self.assertIn("UK", body["sent_items"][0]["sends"][0]["sent_at_uk"])
        self.assertEqual(body["distribution_lists"][0]["list"], "Syria Daily Brief")
        self.assertEqual(body["distribution_lists"][0]["bcc"][0]["email"], "copy@example.com")

        read = self.client.get("/api/v1/portal-records", headers={"Authorization": "Bearer portal-test-api-key"})
        self.assertEqual(read.status_code, 200)
        payload = read.get_json()
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["record_only"])
        self.assertEqual(len(payload["sent_items"]), 1)
        self.assertEqual(len(payload["distribution_lists"]), 1)

        replaced = self.client.put(
            "/api/v1/portal-records",
            data=json.dumps(
                {
                    "tenant": "emerald",
                    "sent_items": [{"item": "Replacement Brief", "document": "Example Replacement.pdf"}],
                    "distribution_lists": [],
                }
            ),
            headers=API_HEADERS,
        )
        self.assertEqual(replaced.status_code, 200, replaced.get_data(as_text=True))
        stored = portal_store.get_portal_records("emerald")
        self.assertEqual(stored["sent_items"][0]["item"], "Replacement Brief")
        self.assertEqual(stored["distribution_lists"], [])

    def test_optional_fields_may_be_empty_or_absent(self):
        response = self._write(
            {
                "tenant": "emerald",
                "sent_items": [
                    {
                        "item": "Sparse Brief",
                        "document": "Example Sparse.pdf",
                        "sender": "Example Desk <desk@example.com>",
                        "sends": [{"sent_at": "2027-01-02T08:00:00Z", "to": [{"email": "alex@example.com"}]}],
                    }
                ],
                "distribution_lists": [{"list": "Sparse List", "status": "Active"}],
            }
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        item = response.get_json()["sent_items"][0]
        self.assertEqual(item["subject"], "")
        self.assertEqual(item["note"], "")
        self.assertEqual(item["region"], "")
        self.assertEqual(item["sends"][0]["cc"], [])
        self.assertEqual(item["sends"][0]["to"][0]["name"], "")
        listed = response.get_json()["distribution_lists"][0]
        self.assertEqual(listed["rule"], "")
        self.assertEqual(listed["to"], [])
        self.assertEqual(listed["bcc"], [])

    def test_storing_records_sends_no_email_and_leaves_subscribers_and_reports_unchanged(self):
        created = self.client.post(
            "/api/v1/reports",
            data=json.dumps(
                {
                    "tenant": "emerald",
                    "region": "Syria",
                    "tier": "Daily Brief",
                    "report_date": "2026-12-27",
                    "title": "Portal draft",
                    "headlines": ["One", "Two", "Three"],
                    "status": "draft",
                    "notify_subscribers": False,
                    "pdf_base64": __import__("base64").b64encode(MINIMAL_PDF).decode("ascii"),
                }
            ),
            headers=API_HEADERS,
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        reports_before = portal_store.list_reports(tenant="emerald", include_unpublished=True)
        subscribers_before = portal_store.list_subscribers("emerald")
        logs_before = portal_store.list_delivery_logs("emerald")

        with patch("portal_mail.requests.post") as mail_post, patch("portal_mail.send_alert") as send_alert:
            written = self._write()
        self.assertEqual(written.status_code, 200, written.get_data(as_text=True))
        mail_post.assert_not_called()
        send_alert.assert_not_called()

        reports_after = portal_store.list_reports(tenant="emerald", include_unpublished=True)
        subscribers_after = portal_store.list_subscribers("emerald")
        logs_after = portal_store.list_delivery_logs("emerald")
        self.assertEqual([item["id"] for item in reports_after], [item["id"] for item in reports_before])
        self.assertEqual([item["email"] for item in subscribers_after], [item["email"] for item in subscribers_before])
        self.assertEqual(len(logs_after), len(logs_before))
        self.assertEqual(len(reports_after), 1)
        self.assertEqual(reports_after[0]["title"], "Portal draft")
        self.assertEqual(subscribers_after[0]["email"], "desk@example.test")

    def test_ops_snapshot_replace_does_not_wipe_records(self):
        written = self._write()
        self.assertEqual(written.status_code, 200)
        replaced = self.client.post(
            "/api/v1/ops-snapshot",
            data=json.dumps(
                {
                    "mode": "replace",
                    "tenant": "emerald",
                    "as_of": "2026-12-27T09:00:00Z",
                    "snapshot_label": "Fixture snapshot",
                    "desks": [
                        {
                            "desk": "Syria Daily Brief",
                            "produced": "Example PDF",
                            "outcome": "Sent",
                            "detail": "Recorded send",
                            "hold": "No hold",
                        }
                    ],
                    "schedule": [
                        {"run": "Morning notes", "when": "06:00 UK", "today": "Done"},
                        {"run": "Midday notes", "when": "12:00 UK", "today": "Done"},
                        {"run": "Afternoon notes", "when": "15:00 UK", "today": "Pending"},
                        {"run": "Evening notes", "when": "18:00 UK", "today": "Pending"},
                    ],
                }
            ),
            headers=API_HEADERS,
        )
        self.assertEqual(replaced.status_code, 200, replaced.get_data(as_text=True))
        stored = portal_store.get_portal_records("emerald")
        self.assertIsNotNone(stored)
        self.assertEqual(stored["sent_items"][0]["item"], "Syria Daily Brief")
        self.assertEqual(stored["distribution_lists"][0]["list"], "Syria Daily Brief")

        self._login("dawn@example.test", "admin-test-password")
        ops = self.client.get("/portal/api/admin/ops?tenant=emerald").get_json()
        self.assertEqual(ops["records"]["sent_items"][0]["sends"][0]["to"][0]["name"], "Alex Example")
        desk = ops["snapshot"]["desks"][0]
        self.assertEqual(desk["desk"], "Syria Daily Brief")
        self.assertTrue(desk.get("sends"))
        records = portal_records.display_payload("emerald")
        self.assertIsNone(portal_records.match_sent_item("Sudan Daily Brief", records))
        self.assertEqual(
            portal_records.match_sent_item("Syria Daily Brief", records)["item"],
            "Syria Daily Brief",
        )
        self.assertEqual(len(ops["snapshot"]["schedule"]), 4)

        dispatch = self.client.get("/portal/api/admin/dispatch?tenant=emerald").get_json()
        self.assertGreaterEqual(dispatch["kpis"]["recorded_sent_items"], 1)
        self.assertGreaterEqual(dispatch["kpis"]["recorded_lists"], 1)
        self.assertGreaterEqual(dispatch["kpis"]["recorded_list_members"], 1)
        self.assertEqual(dispatch["records"]["distribution_lists"][0]["rule"], "Daily, each recipient in a separate email")

    def test_admin_pages_label_records_only(self):
        self._login("dawn@example.test", "admin-test-password")
        reports = self.client.get("/admin/reports")
        self.assertEqual(reports.status_code, 200)
        html = reports.get_data(as_text=True)
        self.assertIn("Records only", html)
        self.assertIn("Sent items", html)
        self.assertIn("Distribution lists", html)
        self.assertIn("recorded-sends", html)
        ops = self.client.get("/admin/ops")
        self.assertEqual(ops.status_code, 200)
        ops_html = ops.get_data(as_text=True)
        self.assertIn("Recorded sent items", ops_html)
        self.assertIn("Distribution lists", ops_html)
        js_response = self.client.get("/static/portal/ops.js")
        js = js_response.get_data(as_text=True)
        js_response.close()
        self.assertIn("escapeHtml", js)
        self.assertIn("deskRecipientSummary", js)
        self.assertNotIn("schedule.slice(0, 3)", js)
        reports_js_response = self.client.get("/static/portal/reports.js")
        reports_js = reports_js_response.get_data(as_text=True)
        reports_js_response.close()
        self.assertIn("textContent", reports_js)
        self.assertIn("Records only", reports_js)


if __name__ == "__main__":
    unittest.main()
