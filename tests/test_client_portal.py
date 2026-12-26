"""Stage 1 client portal: tenant routing, auth isolation, PDFs, sign-off, email."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ["DISABLE_BACKGROUND"] = "1"
os.environ["DISABLE_HISTORICAL_SYNC"] = "1"
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME"):
    os.environ.pop(_name, None)

_TMP = tempfile.TemporaryDirectory()
os.environ["PORTAL_DATA_DIR"] = _TMP.name
os.environ["PORTAL_STORAGE"] = "local"
os.environ["SESSION_SECRET"] = "test-portal-session-secret"
os.environ["PORTAL_API_KEY"] = "test-portal-api-key"
os.environ["PORTAL_ADMIN_EMAIL"] = "dawn@example.com"
os.environ["PORTAL_ADMIN_PASSWORD"] = "admin-pass-not-for-prod"
os.environ["PORTAL_DEMO_EMAIL"] = "client@emerald.example"
os.environ["PORTAL_DEMO_PASSWORD"] = "client-pass-not-for-prod"
os.environ["PORTAL_DEMO_TENANT"] = "emerald"
os.environ.pop("RESEND_API_KEY", None)

from portal import mail, store
from portal.tenants import is_portal_path, tenant_for_host

store.reset_for_tests()
store.ensure_ready()
store.upsert_user(
    email="geo@example.com",
    password="geo-pass-not-for-prod",
    role="client",
    tenant="georiskglobal",
    display_name="Geo client",
)

import app as app_module

PDF_BYTES = b"%PDF-1.4\n1 0 obj<< /Type /Catalog >>endobj\ntrailer<<>>\n%%EOF\n"


def _login(client, email, password, path="/portal/emerald/login"):
    return client.post(path, data={"email": email, "password": password}, follow_redirects=False)


class TenantRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.testing = True
        cls.client = app_module.app.test_client()

    def test_emerald_host_root_opens_the_portal(self):
        response = self.client.get("/", headers={"Host": "emerald-georisk.com"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/portal/emerald/"))
        self.assertEqual(tenant_for_host("www.emerald-georisk.com").slug, "emerald")

    def test_georisk_root_stays_the_public_homepage(self):
        page = self.client.get("/", headers={"Host": "georiskglobal.com"})
        self.assertEqual(page.status_code, 200)
        self.assertIn("Global Geopolitical Risk Intelligence", page.get_data(as_text=True))

    def test_path_aliases_resolve_to_emerald(self):
        for path in ("/portal/emerald", "/portal/emerald/", "/emerald", "/emerald/"):
            response = self.client.get(path)
            self.assertIn(response.status_code, {200, 302}, path)
            if response.status_code == 302:
                self.assertIn("/login", response.headers["Location"])

    def test_map_route_still_works(self):
        page = self.client.get("/map")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"leaflet", page.data.lower())

    def test_portal_paths_are_recognised(self):
        self.assertTrue(is_portal_path("/portal/emerald/login"))
        self.assertTrue(is_portal_path("/api/v1/reports"))
        self.assertTrue(is_portal_path("/", "emerald-georisk.com"))
        self.assertFalse(is_portal_path("/", "georiskglobal.com"))
        self.assertFalse(is_portal_path("/map"))


class AuthIsolationTests(unittest.TestCase):
    def setUp(self):
        app_module.app.testing = True
        self.client = app_module.app.test_client()

    def test_library_requires_login(self):
        response = self.client.get("/portal/emerald/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_emerald_client_cannot_open_another_tenant(self):
        logged = _login(self.client, "client@emerald.example", "client-pass-not-for-prod")
        self.assertEqual(logged.status_code, 302)
        other = self.client.get("/portal/georiskglobal/")
        self.assertEqual(other.status_code, 403)

    def test_wrong_password_is_rejected(self):
        response = _login(self.client, "client@emerald.example", "wrong-password")
        self.assertEqual(response.status_code, 200)
        self.assertIn("not accepted", response.get_data(as_text=True))

    def test_admin_can_open_admin_and_client_cannot(self):
        client = app_module.app.test_client()
        _login(client, "client@emerald.example", "client-pass-not-for-prod")
        denied = client.get("/portal/admin")
        self.assertEqual(denied.status_code, 302)
        admin = app_module.app.test_client()
        signed = _login(admin, "dawn@example.com", "admin-pass-not-for-prod", "/portal/admin/login")
        self.assertEqual(signed.status_code, 302)
        page = admin.get("/portal/admin")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Report desk", page.get_data(as_text=True))
        self.assertIn("/static/portal/emerald-solutions-group-logo-dark-horizontal.png", page.get_data(as_text=True))


class ReportWorkflowTests(unittest.TestCase):
    def setUp(self):
        app_module.app.testing = True
        self.admin = app_module.app.test_client()
        _login(self.admin, "dawn@example.com", "admin-pass-not-for-prod", "/portal/admin/login")
        self.client_user = app_module.app.test_client()
        _login(self.client_user, "client@emerald.example", "client-pass-not-for-prod")

    def _upload(self, status="draft", title="Syria Daily Brief"):
        data = {
            "tenant": "emerald",
            "region": "Syria",
            "tier": "Daily Brief",
            "report_date": "2026-12-26",
            "title": title,
            "headlines": '["Headline one","Headline two","Headline three"]',
            "status": status,
            "notify_subscribers": "false",
        }
        return self.admin.post(
            "/api/v1/reports",
            data={**data, "pdf": (io.BytesIO(PDF_BYTES), "brief.pdf")},
            content_type="multipart/form-data",
            headers={"Authorization": "Bearer test-portal-api-key"},
        )

    def test_publish_api_requires_bearer_token(self):
        denied = app_module.app.test_client().post("/api/v1/reports", json={"tenant": "emerald"})
        self.assertEqual(denied.status_code, 401)

    def test_draft_stays_hidden_until_publish_then_pdf_downloads(self):
        created = self._upload(status="draft", title="Draft Syria brief")
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        report = created.get_json()["report"]
        self.assertEqual(report["status"], "draft")
        hidden = self.client_user.get("/portal/emerald/")
        self.assertEqual(hidden.status_code, 200)
        self.assertNotIn("Draft Syria brief", hidden.get_data(as_text=True))
        pdf_hidden = self.client_user.get(f"/portal/emerald/reports/{report['id']}/pdf")
        self.assertEqual(pdf_hidden.status_code, 404)

        published = self.admin.post(f"/api/v1/reports/{report['id']}/publish", json={"notify_subscribers": False})
        self.assertEqual(published.status_code, 200)
        self.assertEqual(published.get_json()["report"]["status"], "published")

        library = self.client_user.get("/portal/emerald/?region=Syria&tier=Daily+Brief&q=Draft")
        html = library.get_data(as_text=True)
        self.assertIn("Draft Syria brief", html)
        self.assertIn("Headline one", html)
        self.assertIn("View PDF", html)
        self.assertIn("Download PDF", html)

        view = self.client_user.get(f"/portal/emerald/reports/{report['id']}/pdf")
        self.assertEqual(view.status_code, 200)
        self.assertEqual(view.mimetype, "application/pdf")
        self.assertTrue(view.data.startswith(b"%PDF"))
        download = self.client_user.get(f"/portal/emerald/reports/{report['id']}/download")
        self.assertEqual(download.status_code, 200)
        self.assertIn("attachment", download.headers.get("Content-Disposition", ""))

        geo = app_module.app.test_client()
        _login(geo, "geo@example.com", "geo-pass-not-for-prod", "/portal/georiskglobal/login")
        stolen = geo.get(f"/portal/emerald/reports/{report['id']}/pdf")
        self.assertEqual(stolen.status_code, 403)

    def test_hold_keeps_report_off_the_client_library(self):
        created = self._upload(status="draft", title="Hold me")
        report_id = created.get_json()["report"]["id"]
        held = self.admin.post(f"/portal/admin/reports/{report_id}/hold")
        self.assertEqual(held.status_code, 302)
        library = self.client_user.get("/portal/emerald/")
        self.assertNotIn("Hold me", library.get_data(as_text=True))

    def test_admin_manual_upload_creates_a_draft(self):
        response = self.admin.post(
            "/portal/admin/upload",
            data={
                "tenant": "emerald",
                "title": "Manual weekly",
                "report_date": "2026-12-26",
                "region": "Iraq",
                "tier": "Weekly Brief",
                "headline_1": "One",
                "headline_2": "Two",
                "headline_3": "Three",
                "status": "draft",
                "pdf": (io.BytesIO(PDF_BYTES), "weekly.pdf"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        drafts = store.list_reports(tenant="emerald", status="draft")
        self.assertTrue(any(item["title"] == "Manual weekly" for item in drafts))


class ResendPayloadTests(unittest.TestCase):
    def test_email_payload_contains_headlines_and_portal_link(self):
        report = {
            "id": "abc123",
            "title": "Middle East Weekly",
            "region": "Middle East",
            "tier": "Weekly Brief",
            "report_date": "2026-12-26",
            "headlines": ["Alpha", "Bravo", "Charlie"],
            "pdf_name": "weekly.pdf",
        }
        payload = mail.build_email(
            tenant_slug="emerald",
            report=report,
            recipient="desk@example.com",
            portal_url="https://emerald-georisk.com/portal/reports/abc123",
        )
        self.assertEqual(payload["from"], "riskdesk@emerald-georisk.com")
        self.assertEqual(payload["to"], ["desk@example.com"])
        self.assertIn("Alpha", payload["text"])
        self.assertIn("Bravo", payload["html"])
        self.assertIn("https://emerald-georisk.com/portal/reports/abc123", payload["html"])
        self.assertIn("#071A14", payload["html"])
        self.assertNotIn("attachments", payload)

    def test_dry_run_when_resend_key_is_missing(self):
        os.environ.pop("RESEND_API_KEY", None)
        result = mail.send_email({"subject": "Test", "to": ["desk@example.com"]})
        self.assertTrue(result["ok"])
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["status"], "dry_run")

    def test_mocked_resend_send(self):
        os.environ["RESEND_API_KEY"] = "re_test_key"
        fake = Mock()
        fake.status_code = 200
        fake.json.return_value = {"id": "email_123"}
        fake.text = "{}"
        with patch("portal.mail.requests.post", return_value=fake) as posted:
            result = mail.send_email(
                {
                    "from": "riskdesk@emerald-georisk.com",
                    "to": ["desk@example.com"],
                    "subject": "Hello",
                    "html": "<p>Hi</p>",
                    "text": "Hi",
                }
            )
        os.environ.pop("RESEND_API_KEY", None)
        self.assertTrue(result["ok"])
        self.assertEqual(result["id"], "email_123")
        posted.assert_called_once()
        args, kwargs = posted.call_args
        self.assertEqual(args[0], "https://api.resend.com/emails")
        self.assertIn("Bearer re_test_key", kwargs["headers"]["Authorization"])


if __name__ == "__main__":
    unittest.main()
