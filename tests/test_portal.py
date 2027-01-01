"""Tenant routing, auth isolation, PDF publish, and Resend payload coverage."""

from __future__ import annotations

import io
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
import portal_mail
import portal_store

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


class PortalTests(unittest.TestCase):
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

    def _login(self, email: str, password: str, tenant: str = "emerald"):
        return self.client.post(
            "/portal/login",
            data={"email": email, "password": password, "tenant": tenant, "next": "/portal/emerald"},
            follow_redirects=False,
        )

    def _publish(self, **overrides):
        payload = {
            "tenant": "emerald",
            "region": "Syria",
            "tier": "Daily Brief",
            "report_date": "2026-12-26",
            "title": "Syria morning brief",
            "headlines": ["Headline one", "Headline two", "Headline three"],
            "status": "draft",
            "notify_subscribers": False,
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

    def test_georisk_home_is_unchanged(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Global Geopolitical Risk Intelligence", page.get_data(as_text=True))

    def test_emerald_host_root_opens_the_public_page(self):
        page = self.client.get("/", headers={"Host": "emerald-georisk.com"})
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("Coming soon - 2027", html)
        self.assertIn("Risk Intelligence", html)
        self.assertIn("Staff and client sign-in", html)
        self.assertNotIn("/portal/login?next=", page.headers.get("Location", ""))

    def test_path_aliases_resolve_to_emerald_library(self):
        alias = self.client.get("/emerald")
        self.assertEqual(alias.status_code, 302)
        self.assertTrue(alias.headers.get("Location", "").endswith("/portal/emerald"))
        library = self.client.get("/portal/emerald")
        self.assertEqual(library.status_code, 302)
        self.assertIn("/portal/login", library.headers.get("Location", ""))

    def test_login_and_library_render_emerald_branding(self):
        login = self.client.get("/portal/login")
        self.assertEqual(login.status_code, 200)
        html = login.get_data(as_text=True)
        self.assertIn("/static/portal/brand/emerald-georiskglobal-light.webp", html)
        self.assertIn("/static/portal/ivory.css", html)
        self.assertIn('alt="Emerald GeoRiskGlobal"', html)
        self.assertNotIn("emerald-solutions-group-logo", html)
        css = self.client.get("/static/portal/portal.css")
        self.assertIn("#071A14", css.get_data(as_text=True))
        css.close()
        signed = self._login("client@example.test", "client-test-password")
        self.assertEqual(signed.status_code, 302)
        library = self.client.get("/portal/emerald")
        self.assertEqual(library.status_code, 200)
        body = library.get_data(as_text=True)
        self.assertIn("/static/portal/brand/emerald-georiskglobal-light.webp", body)
        self.assertIn('alt="Emerald GeoRiskGlobal"', body)
        self.assertNotIn("emerald-solutions-group-logo", body)
        self.assertIn("Intelligence library", body)

    def test_client_cannot_open_admin_or_other_tenant(self):
        self._login("client@example.test", "client-test-password")
        admin = self.client.get("/portal/admin")
        self.assertEqual(admin.status_code, 403)
        other = self.client.get("/portal/georiskglobal")
        self.assertEqual(other.status_code, 403)

    def test_draft_is_hidden_until_publish_and_pdf_downloads(self):
        created = self._publish()
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        report_id = created.get_json()["report_id"]
        self._login("client@example.test", "client-test-password")
        hidden = self.client.get("/portal/api/reports?tenant=emerald")
        self.assertEqual(hidden.status_code, 200)
        self.assertEqual(hidden.get_json()["reports"], [])
        pdf_hidden = self.client.get(f"/portal/reports/{report_id}/pdf")
        self.assertEqual(pdf_hidden.status_code, 404)
        published = self.client.post(
            f"/api/v1/reports/{report_id}/publish",
            data=json.dumps({"notify_subscribers": False}),
            content_type="application/json",
            headers={"Authorization": "Bearer portal-test-api-key"},
        )
        self.assertEqual(published.status_code, 200, published.get_data(as_text=True))
        visible = self.client.get("/portal/api/reports?tenant=emerald")
        reports = visible.get_json()["reports"]
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["title"], "Syria morning brief")
        self.assertEqual(reports[0]["headlines"][:3], ["Headline one", "Headline two", "Headline three"])
        pdf = self.client.get(f"/portal/reports/{report_id}/pdf?download=1")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf.mimetype, "application/pdf")
        self.assertTrue(pdf.data.startswith(b"%PDF"))
        self.assertIn("attachment", pdf.headers.get("Content-Disposition", ""))

    def test_admin_can_upload_pdf_and_hold_draft(self):
        self._login("dawn@example.test", "admin-test-password")
        admin = self.client.get("/portal/admin")
        self.assertEqual(admin.status_code, 200)
        upload = self.client.post(
            "/api/v1/reports",
            data={
                "tenant": "emerald",
                "region": "Iraq",
                "tier": "Weekly Brief",
                "report_date": "2026-12-26",
                "title": "Iraq weekly",
                "headlines": json.dumps(["A", "B", "C"]),
                "status": "draft",
                "notify_subscribers": "false",
                "pdf": (io.BytesIO(MINIMAL_PDF), "iraq.pdf"),
            },
        )
        self.assertEqual(upload.status_code, 201, upload.get_data(as_text=True))
        self.assertEqual(upload.get_json()["report"]["headlines"][:3], ["A", "B", "C"])
        report_id = upload.get_json()["report_id"]
        held = self.client.post(f"/api/v1/reports/{report_id}/hold")
        self.assertEqual(held.status_code, 200)
        self.assertEqual(held.get_json()["report"]["status"], "held")

    def test_publish_api_rejects_missing_key(self):
        response = self.client.post("/api/v1/reports", json={"title": "Nope"})
        self.assertEqual(response.status_code, 401)

    def test_resend_payload_and_dry_run(self):
        tenant = {
            "slug": "emerald",
            "name": "Emerald Solutions",
            "theme": "#071A14",
            "accent": "#3DDC97",
            "from_email": "riskdesk@emerald-georisk.com",
            "bcc_email": "dmillyard@emerald-solutions.com",
            "reply_to_email": "dmillyard@emerald-solutions.com",
        }
        report = {
            "title": "Syria morning brief",
            "region": "Syria",
            "tier": "Daily Brief",
            "report_date": "2026-12-26",
            "headlines": ["One", "Two", "Three"],
            "filename": "syria.pdf",
        }
        payload = portal_mail.build_alert_email(
            tenant=tenant,
            report=report,
            portal_url="https://emerald-georisk.com/",
        )
        self.assertEqual(payload["from"], "Emerald Solutions Syria Risk Desk <riskdesk@emerald-georisk.com>")
        self.assertEqual(payload["bcc"], ["dmillyard@emerald-solutions.com"])
        self.assertEqual(payload["reply_to"], "dmillyard@emerald-solutions.com")
        self.assertEqual(payload["subject"], "Emerald Solutions Syria Daily Brief – 26 December 2026")
        self.assertNotIn("Brief Brief", payload["subject"])
        self.assertIn("One", payload["html"])
        self.assertIn("Dear Subscriber,", payload["html"])
        self.assertIn("We hope you and the team are all keeping well.", payload["html"])
        self.assertIn("Please kindly find attached <strong>Syria Daily Brief &ndash; 26 December 2026</strong>.", payload["html"])
        self.assertNotIn("we hope you and the team are keeping well.", payload["html"])
        self.assertIn("Please don't hesitate to contact us for any support needed for your operations.", payload["html"])
        self.assertIn("Kind regards,", payload["html"])
        self.assertIn(">Dawn</p>", payload["html"])
        self.assertIn("Dawn", payload["html"])
        self.assertIn("cid:emerald-sig-logo", payload["html"])
        self.assertIn("Disclaimer:&nbsp;", payload["html"])
        self.assertIn("riskdesk@emerald-georisk.com", payload["html"])
        self.assertNotIn("#071A14", payload["html"])
        self.assertNotIn("cid:emerald-hero-logo", payload["html"])
        self.assertNotIn("Saturday 26 December 2026", payload["html"])
        self.assertNotIn(" · ", payload["html"])
        self.assertNotIn("client portal", payload["html"])
        dry = portal_mail.send_alert(recipients=["desk@example.test"], payload=payload)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(dry["delivered"], 0)

        created = self._publish(status="published", notify_subscribers=True)
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        portal_store.upsert_subscriber(
            tenant="emerald",
            email="desk@example.test",
            regions=["Syria"],
            tiers=["Daily Brief"],
        )
        report_id = created.get_json()["report_id"]
        captured = {}

        def fake_post(url, headers=None, data=None, timeout=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["body"] = json.loads(data)

            class Result:
                status_code = 200
                text = '{"id":"email_123"}'

            return Result()

        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            with patch("portal_mail.requests.post", side_effect=fake_post):
                published = self.client.post(
                    f"/api/v1/reports/{report_id}/publish",
                    data=json.dumps({"notify_subscribers": True}),
                    content_type="application/json",
                    headers={"Authorization": "Bearer portal-test-api-key"},
                )
        self.assertEqual(published.status_code, 200)
        # Already published; notify still runs and should call Resend.
        self.assertEqual(captured.get("url"), "https://api.resend.com/emails")
        self.assertEqual(captured["body"]["from"], "Emerald Solutions Syria Risk Desk <riskdesk@emerald-georisk.com>")
        self.assertEqual(captured["body"]["to"], ["desk@example.test"])
        self.assertEqual(captured["body"]["bcc"], ["dmillyard@emerald-solutions.com"])
        self.assertEqual(captured["body"]["reply_to"], "dmillyard@emerald-solutions.com")
        self.assertIn("Headline one", captured["body"]["html"])
        logs = portal_store.list_delivery_logs("emerald")
        self.assertTrue(any(item["recipient"] == "desk@example.test" for item in logs))
        self.assertTrue(any("dmillyard@emerald-solutions.com" in (item.get("detail") or "") or item["recipient"] == "dmillyard@emerald-solutions.com" for item in logs))

    def test_admin_can_override_bcc_and_reply_to(self):
        self._login("dawn@example.test", "admin-test-password")
        saved = self.client.post(
            "/portal/api/admin/settings",
            data=json.dumps({
                "tenant": "emerald",
                "bcc_email": "ops@example.test",
                "reply_to_email": "desk@example.test",
            }),
            content_type="application/json",
        )
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        settings = saved.get_json()["settings"]
        self.assertEqual(settings["from_email"], "Emerald Solutions Risk Desk <riskdesk@emerald-georisk.com>")
        self.assertEqual(settings["effective_bcc_email"], "dmillyard@emerald-solutions.com")
        self.assertEqual(settings["effective_reply_to_email"], "dmillyard@emerald-solutions.com")
        tenant = {
            "slug": "emerald",
            "name": "Emerald Solutions",
            "bcc_override": "ops@example.test",
            "reply_to_override": "desk@example.test",
        }
        payload = portal_mail.build_alert_email(
            tenant=tenant,
            report={"title": "Override", "region": "Syria", "tier": "Daily Brief", "report_date": "2026-12-26", "headlines": ["A"]},
            portal_url="https://emerald-georisk.com/",
        )
        self.assertEqual(payload["bcc"], ["dmillyard@emerald-solutions.com"])
        self.assertEqual(payload["reply_to"], "dmillyard@emerald-solutions.com")
        self.assertEqual(payload["from"], "Emerald Solutions Syria Risk Desk <riskdesk@emerald-georisk.com>")

    def test_published_from_header_follows_report_and_from_name_override(self):
        portal_store.upsert_subscriber(
            tenant="emerald",
            email="me@example.test",
            regions=["Middle East"],
            tiers=["Daily Brief"],
        )
        portal_store.upsert_subscriber(
            tenant="emerald",
            email="iraq@example.test",
            regions=["Iraq"],
            tiers=["Daily Brief"],
        )
        captured = []

        def fake_post(url, headers=None, data=None, timeout=None):
            captured.append(json.loads(data))

            class Result:
                status_code = 200
                text = '{"id":"email_from"}'

            return Result()

        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            with patch("portal_mail.requests.post", side_effect=fake_post):
                middle_east = self._publish(
                    region="Middle East",
                    title="Middle East daily",
                    status="published",
                    notify_subscribers=True,
                    filename="me-daily.pdf",
                )
                iraq = self._publish(
                    region="Iraq",
                    title="Iraq daily",
                    status="published",
                    notify_subscribers=True,
                    filename="iraq-daily.pdf",
                    fromName="Emerald Solutions Iraq Desk",
                )
        self.assertEqual(middle_east.status_code, 201, middle_east.get_data(as_text=True))
        self.assertEqual(iraq.status_code, 201, iraq.get_data(as_text=True))
        from_headers = [item["from"] for item in captured]
        self.assertIn("Emerald Solutions Middle East Risk Desk <riskdesk@emerald-georisk.com>", from_headers)
        self.assertIn("Emerald Solutions Iraq Desk <riskdesk@emerald-georisk.com>", from_headers)
        stored = portal_store.get_report(iraq.get_json()["report_id"])
        self.assertEqual(stored.get("from_name"), "Emerald Solutions Iraq Desk")


class PortalMapRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.testing = True
        cls.client = app_module.app.test_client()

    def test_map_and_reports_pages_still_load(self):
        for path in ("/map", "/reports", "/briefing"):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200, path)
            page.close()
