"""Admin reports dispatch dashboard: auth, live JSON shape, and HTML rendering."""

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
import portal_store

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
SUBSCRIBER_EMAIL = "desk@example.test"


class AdminDispatchTests(unittest.TestCase):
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
            email=SUBSCRIBER_EMAIL,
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

    def _publish(self, **overrides):
        payload = {
            "tenant": "emerald",
            "region": "Syria",
            "tier": "Daily Brief",
            "report_date": "2026-12-27",
            "title": "Syria morning brief",
            "headlines": ["Headline one", "Headline two", "Headline three"],
            "status": "draft",
            "notify_subscribers": False,
            "risk_rating": "High",
            "filename": "syria-daily.pdf",
            "pdf_base64": __import__("base64").b64encode(MINIMAL_PDF).decode("ascii"),
        }
        payload.update(overrides)
        return self.client.post(
            "/api/v1/reports",
            data=json.dumps(payload),
            content_type="application/json",
            headers={"Authorization": "Bearer portal-test-api-key"},
        )

    def test_unauthenticated_html_redirects_to_login(self):
        for path in ("/admin/reports", "/admin/dispatch", "/portal/admin/reports"):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 302, path)
            location = page.headers.get("Location", "")
            self.assertIn("/portal/login", location)
            self.assertIn("next=", location)
            self.assertNotIn(SUBSCRIBER_EMAIL, page.get_data(as_text=True))

    def test_unauthenticated_json_is_rejected_without_leaking_emails(self):
        for path in ("/portal/api/admin/dispatch", "/admin/api/dispatch", "/api/v1/admin/dispatch"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 401, path)
            body = response.get_data(as_text=True)
            self.assertNotIn(SUBSCRIBER_EMAIL, body)
            self.assertNotIn("resend", body.lower())
            payload = response.get_json()
            self.assertFalse(payload["ok"])

    def test_client_cannot_open_dashboard_or_api(self):
        self._login("client@example.test", "client-test-password")
        page = self.client.get("/admin/reports")
        self.assertEqual(page.status_code, 403)
        api = self.client.get("/portal/api/admin/dispatch")
        self.assertEqual(api.status_code, 403)
        self.assertNotIn(SUBSCRIBER_EMAIL, api.get_data(as_text=True))

    def test_admin_html_dashboard_renders(self):
        self._login("dawn@example.test", "admin-test-password")
        page = self.client.get("/admin/reports")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("Reports dispatch", html)
        self.assertIn("Reports Today", html)
        self.assertIn("Emails Sent Today", html)
        self.assertIn("Active Subscribers", html)
        self.assertIn("Delivery Rate / Failed", html)
        self.assertIn("Last 7 Days", html)
        self.assertIn("Draft / Unpublished", html)
        self.assertIn("Active distribution lists", html)
        self.assertIn("/static/portal/reports.js", html)
        css = self.client.get("/static/portal/reports.css")
        self.assertIn("#071A14", css.get_data(as_text=True))
        css.close()
        self.assertNotIn(SUBSCRIBER_EMAIL, html)

    def test_admin_json_response_shape_uses_live_store_data(self):
        created = self._publish(status="published", notify_subscribers=True)
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        report_id = created.get_json()["report_id"]
        self._login("dawn@example.test", "admin-test-password")
        response = self.client.get("/portal/api/admin/dispatch?tenant=emerald")
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        for key in ("kpis", "reports", "subscribers", "distribution", "refreshed_at", "refreshed_at_uk", "regions"):
            self.assertIn(key, payload)
        for key in ("reports_today", "emails_sent_today", "active_subscribers", "delivery_rate", "failed"):
            self.assertIn(key, payload["kpis"])
        self.assertEqual(payload["kpis"]["active_subscribers"], 1)
        self.assertTrue(payload["reports"])
        report = next(item for item in payload["reports"] if item["id"] == report_id)
        self.assertEqual(report["title"], "Syria morning brief")
        self.assertEqual(report["region"], "Syria")
        self.assertEqual(report["tier"], "Daily Brief")
        self.assertEqual(report["report_date"], "2026-12-27")
        self.assertEqual(report["risk_rating"], "High")
        self.assertTrue(report["pdf_url"].endswith("/pdf"))
        self.assertIn("published_at_uk", report)
        self.assertIn("published_at_damascus", report)
        self.assertTrue(report["deliveries"])
        delivery = next(item for item in report["deliveries"] if item["email"] == SUBSCRIBER_EMAIL)
        self.assertEqual(delivery["name"], "Desk Recipient")
        self.assertEqual(delivery["status"], "pending")
        self.assertIn("timestamp_uk", delivery)
        self.assertIn("timestamp_damascus", delivery)
        stored = portal_store.read_dispatch(report_id)
        self.assertIsNotNone(stored)
        self.assertEqual(stored["report_id"], report_id)
        self.assertTrue(any(item["recipient"] == SUBSCRIBER_EMAIL for item in stored["deliveries"]))

    def test_api_key_can_read_dispatch_json(self):
        response = self.client.get(
            "/api/v1/admin/dispatch",
            headers={"Authorization": "Bearer portal-test-api-key"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertIn("kpis", payload)

    def test_publish_persists_resend_id_per_recipient(self):
        created = self._publish(status="draft", notify_subscribers=False)
        report_id = created.get_json()["report_id"]

        def fake_post(url, headers=None, data=None, timeout=None):
            class Result:
                status_code = 200
                text = '{"id":"email_live_123"}'

            return Result()

        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            with patch("portal_mail.requests.post", side_effect=fake_post):
                published = self.client.post(
                    f"/api/v1/reports/{report_id}/publish",
                    data=json.dumps({"notify_subscribers": True}),
                    content_type="application/json",
                    headers={"Authorization": "Bearer portal-test-api-key"},
                )
        self.assertEqual(published.status_code, 200, published.get_data(as_text=True))
        logs = portal_store.list_delivery_logs(report_id=report_id, limit=50)
        recipient = next(item for item in logs if item["recipient"] == SUBSCRIBER_EMAIL)
        self.assertEqual(recipient["status"], "sent")
        self.assertEqual(recipient["resend_id"], "email_live_123")
        self.assertEqual(recipient["recipient_name"], "Desk Recipient")
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/admin/dispatch").get_json()
        report = next(item for item in payload["reports"] if item["id"] == report_id)
        delivery = next(item for item in report["deliveries"] if item["email"] == SUBSCRIBER_EMAIL)
        self.assertEqual(delivery["resend_id"], "email_live_123")
        self.assertEqual(delivery["status"], "sent")
        self.assertGreaterEqual(payload["kpis"]["emails_sent_today"], 1)


if __name__ == "__main__":
    unittest.main()
