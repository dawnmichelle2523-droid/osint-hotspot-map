"""Emerald briefing email subject, layout, logos, CID attachments, and optional metadata."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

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
import portal_config
import portal_mail
import portal_store

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _tiny_jpeg() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (24, 32), (7, 26, 20)).save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


def _one_page_pdf() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (400, 560), (7, 26, 20)).save(buffer, format="PDF")
    return buffer.getvalue()
TENANT = {
    "slug": "emerald",
    "name": "Emerald Solutions",
    "from_email": "riskdesk@emerald-georisk.com",
    "bcc_email": "dmillyard@emerald-solutions.com",
    "reply_to_email": "dmillyard@emerald-solutions.com",
}


def _report(**overrides):
    payload = {
        "title": "Syria morning brief",
        "region": "Syria",
        "tier": "Daily Brief",
        "report_date": "2026-12-26",
        "headlines": [
            "Southern incursions continue: Israeli armour escorted bulldozers at Jubata al-Khashab.",
            "Senior arrest in Damascus — Internal Security detained a former official.",
            "Local disputes drive violence",
        ],
        "filename": "syria.pdf",
    }
    payload.update(overrides)
    return payload


class PortalEmailTests(unittest.TestCase):
    def test_subject_never_duplicates_brief(self):
        cases = (
            ("Syria", "Daily Brief", "Emerald Solutions Syria Daily Brief – 26 December 2026"),
            ("Middle East", "Daily Brief", "Emerald Solutions Middle East Daily Brief – 26 December 2026"),
            ("Syria", "Risk Assessment", "Emerald Solutions Syria Risk Assessment – 26 December 2026"),
        )
        for region, tier, expected in cases:
            payload = portal_mail.build_alert_email(
                tenant=TENANT,
                report=_report(region=region, tier=tier),
                portal_url="https://emerald-georisk.com/",
            )
            self.assertEqual(payload["subject"], expected)
            self.assertNotIn("Brief Brief", payload["subject"])
            self.assertNotIn(" · ", payload["subject"])

    def test_from_header_is_report_specific(self):
        mailbox = "riskdesk@emerald-georisk.com"
        cases = (
            ("Syria", "Daily Brief", f"Emerald Solutions Syria Risk Desk <{mailbox}>"),
            ("Syria", "Weekly Brief", f"Emerald Solutions Syria Risk Desk <{mailbox}>"),
            ("Syria", "Monthly Brief", f"Emerald Solutions Syria Risk Desk <{mailbox}>"),
            ("Middle East", "Daily Brief", f"Emerald Solutions Middle East Risk Desk <{mailbox}>"),
            ("Middle East", "Weekly Brief", f"Emerald Solutions Middle East Risk Desk <{mailbox}>"),
            ("Middle East", "Monthly Brief", f"Emerald Solutions Middle East Risk Desk <{mailbox}>"),
            ("Syria", "Risk Assessment", f"Emerald Solutions Risk Desk <{mailbox}>"),
            ("Middle East", "Risk Assessment", f"Emerald Solutions Risk Desk <{mailbox}>"),
            ("Iraq", "Weekly Brief", f"Emerald Solutions Risk Desk <{mailbox}>"),
            ("Saudi Arabia", "Daily Brief", f"Emerald Solutions Risk Desk <{mailbox}>"),
        )
        for region, tier, expected_from in cases:
            payload = portal_mail.build_alert_email(
                tenant=TENANT,
                report=_report(region=region, tier=tier),
                portal_url="https://emerald-georisk.com/",
            )
            self.assertEqual(payload["from"], expected_from, f"{region} {tier}")
            self.assertTrue(payload["subject"].startswith("Emerald Solutions "))
            self.assertIn(region, payload["subject"])

        override = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(fromName="Emerald Solutions Levant Desk"),
            portal_url="https://emerald-georisk.com/",
        )
        self.assertEqual(
            override["from"],
            f"Emerald Solutions Levant Desk <{mailbox}>",
        )
        explicit = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(region="Iraq", tier="Daily Brief"),
            portal_url="https://emerald-georisk.com/",
            from_name="Emerald Solutions Iraq Desk",
        )
        self.assertEqual(
            explicit["from"],
            f"Emerald Solutions Iraq Desk <{mailbox}>",
        )

        with patch.dict(
            os.environ,
            {"FROM_EMAIL": "Emerald Solutions Risk Desk <riskdesk@emerald-georisk.com>"},
        ):
            rewritten = portal_mail.build_alert_email(
                tenant=TENANT,
                report=_report(),
                portal_url="https://emerald-georisk.com/",
            )
        self.assertEqual(
            rewritten["from"],
            f"Emerald Solutions Syria Risk Desk <{mailbox}>",
        )
        self.assertEqual(
            portal_config.from_header_for(TENANT),
            f"Emerald Solutions Risk Desk <{mailbox}>",
        )

    def test_masthead_heading_is_plain_uk_desk_style(self):
        payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(region="Iraq", tier="Weekly Brief"),
            portal_url="https://emerald-georisk.com/",
        )
        html = payload["html"]
        self.assertIn("Iraq Weekly Brief", html)
        self.assertIn("Saturday 26 December 2026", html)
        self.assertNotIn("Sat 26 Dec 2026", html)
        self.assertNotIn("Iraq Weekly Brief ·", html)
        self.assertNotIn("A new report has been published", html)
        self.assertNotIn("client portal", html)
        self.assertIn("Dear Subscriber,", html)
        self.assertIn("We hope you and the team are all keeping well.", html)
        self.assertIn("Please kindly find attached <strong>Iraq Weekly Brief &ndash; 26 December 2026</strong>.", html)
        self.assertNotIn("Dear Subscriber, we hope", html)
        self.assertIn("border-bottom: 3px solid #15803D", html)
        self.assertIn("padding: 14px 26px", html)
        self.assertIn("Please don't hesitate to contact us for any support needed for your operations.", html)
        self.assertIn(">Dawn</p>", html)

    def test_syria_report_email_omits_masthead_banner_and_logo(self):
        jpeg = _tiny_jpeg()
        payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(
                risk_rating="HIGH RISK",
                movement="Daylight-only. Avoid Quneitra.",
                cover_image_base64=base64.b64encode(jpeg).decode("ascii"),
                cover_image_mime="image/jpeg",
                quick_context="Southern pressure continues: keep routes under review.",
            ),
            portal_url="https://emerald-georisk.com/",
            pdf_bytes=MINIMAL_PDF,
            recipient_name="Dawn",
        )
        html = payload["html"]
        self.assertNotIn("#071A14", html)
        self.assertNotIn("border-bottom: 3px solid #15803D", html)
        self.assertNotIn("Tight Dark-Emerald Masthead", html)
        self.assertNotIn('src="cid:emerald-hero-logo"', html)
        self.assertNotIn("cid:emerald-hero-logo", html)
        self.assertNotIn('alt="Emerald Solutions Syria"', html)
        self.assertNotIn("Saturday 26 December 2026", html)
        self.assertIn("Dear Dawn,", html)
        self.assertIn("We hope you and the team are all keeping well.", html)
        self.assertIn("Please kindly find attached <strong>Syria Daily Brief &ndash; 26 December 2026</strong>.", html)
        greeting_at = html.find("Dear Dawn,")
        cover_at = html.find('src="cid:report-cover-p1"')
        context_at = html.find("QUICK CONTEXT")
        self.assertGreater(greeting_at, 0)
        self.assertGreater(cover_at, greeting_at)
        self.assertGreater(context_at, cover_at)
        self.assertIn('src="cid:report-cover-p1"', html)
        self.assertIn("QUICK CONTEXT", html)
        self.assertIn("border-left:3px solid #1f6f54;background:#f6faf8;padding:12px 15px;", html)
        self.assertIn("Please don't hesitate to contact us for any support needed for your operations.", html)
        self.assertIn("Kind regards,", html)
        self.assertIn(">Dawn</p>", html)
        self.assertIn("cid:emerald-sig-logo", html)
        self.assertIn("cid:emerald-sig-mail", html)
        self.assertIn("cid:emerald-sig-globe", html)
        self.assertIn("cid:emerald-sig-social", html)
        self.assertIn("Dawn</strong> Millyard", html)
        self.assertIn("riskdesk@emerald-georisk.com", html)
        self.assertIn("dmillyard@emerald-solutions.com", html)
        assets = {item["content_id"]: item for item in payload["inline_assets"]}
        self.assertEqual(
            set(assets),
            {
                "emerald-sig-logo",
                "emerald-sig-mail",
                "emerald-sig-globe",
                "emerald-sig-social",
                "report-cover-p1",
            },
        )
        self.assertNotIn("emerald-hero-logo", assets)
        self.assertFalse(
            any(item.get("filename") == "emerald-solutions-syria-logo-dark.png" for item in payload["inline_assets"])
        )

        captured = {}

        def fake_post(url, headers=None, data=None, timeout=None):
            captured["body"] = json.loads(data)

            class Result:
                status_code = 200
                text = '{"id":"email_123"}'

            return Result()

        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            result = portal_mail.send_alert(
                recipients=["desk@example.test"],
                payload=payload,
                http_post=fake_post,
            )
        self.assertEqual(result["delivered"], 1)
        sent = captured["body"]["attachments"]
        cids = {item.get("content_id") for item in sent if item.get("content_id")}
        self.assertEqual(
            cids,
            {
                "emerald-sig-logo",
                "emerald-sig-mail",
                "emerald-sig-globe",
                "emerald-sig-social",
                "report-cover-p1",
            },
        )
        self.assertFalse(any(item.get("filename") == "emerald-solutions-syria-logo-dark.png" for item in sent))
        self.assertNotIn("cid:emerald-hero-logo", captured["body"]["html"])
        self.assertNotIn("#071A14", captured["body"]["html"])

    def test_syria_and_group_masthead_logos(self):
        syria = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(region="Syria"),
            portal_url="https://emerald-georisk.com/",
        )
        self.assertNotIn('src="cid:emerald-hero-logo"', syria["html"])
        self.assertNotIn('alt="Emerald Solutions Syria"', syria["html"])
        syria_cids = {item["content_id"] for item in syria["inline_assets"]}
        self.assertNotIn("emerald-hero-logo", syria_cids)
        self.assertEqual(syria.get("_hero_logo"), "")

        iraq = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(region="Iraq", tier="Weekly Brief"),
            portal_url="https://emerald-georisk.com/",
        )
        self.assertIn('src="cid:emerald-hero-logo"', iraq["html"])
        self.assertIn('alt="Emerald GeoRiskGlobal"', iraq["html"])
        self.assertNotIn("emerald-solutions-group-logo", iraq["html"])
        self.assertIn("#071A14", iraq["html"])
        self.assertIn("Saturday 26 December 2026", iraq["html"])
        iraq_assets = {item["content_id"]: item["filename"] for item in iraq["inline_assets"]}
        self.assertEqual(iraq_assets["emerald-hero-logo"], "emerald-georiskglobal-dark-horizontal.png")
        self.assertEqual(iraq.get("_hero_logo"), "emerald-georiskglobal-dark-horizontal.png")
        self.assertEqual(iraq_assets["emerald-sig-logo"], "emerald-georiskglobal-light-horizontal.png")

    def test_inline_cid_attachments_include_masthead_and_signature(self):
        payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(),
            portal_url="https://emerald-georisk.com/",
            pdf_bytes=MINIMAL_PDF,
        )
        assets = {item["content_id"]: item for item in payload["inline_assets"]}
        self.assertEqual(
            set(assets),
            {
                "emerald-sig-logo",
                "emerald-sig-mail",
                "emerald-sig-globe",
                "emerald-sig-social",
            },
        )
        for item in assets.values():
            raw = base64.b64decode(item["content"])
            self.assertTrue(raw.startswith(b"\x89PNG"))
            self.assertGreater(len(raw), 1000)
        html = payload["html"]
        for cid in assets:
            self.assertIn(f"cid:{cid}", html)
        self.assertNotIn("cid:emerald-hero-logo", html)
        self.assertIn('width="210"', html)
        self.assertIn('alt="Emerald GeoRiskGlobal"', html)
        self.assertIn("Dawn</strong> Millyard", html)
        self.assertIn("cid:emerald-sig-social", html)
        self.assertTrue(payload["attachments"])

        captured = {}

        def fake_post(url, headers=None, data=None, timeout=None):
            captured["body"] = json.loads(data)

            class Result:
                status_code = 200
                text = '{"id":"email_123"}'

            return Result()

        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            result = portal_mail.send_alert(
                recipients=["desk@example.test"],
                payload=payload,
                http_post=fake_post,
            )
        self.assertEqual(result["delivered"], 1)
        sent = captured["body"]["attachments"]
        cids = {item.get("content_id") for item in sent if item.get("content_id")}
        self.assertEqual(
            cids,
            {
                "emerald-sig-logo",
                "emerald-sig-mail",
                "emerald-sig-globe",
                "emerald-sig-social",
            },
        )
        self.assertTrue(any(item.get("filename") == "syria.pdf" and not item.get("content_id") for item in sent))

        group = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(region="Iraq", tier="Weekly Brief", filename="iraq.pdf"),
            portal_url="https://emerald-georisk.com/",
            pdf_bytes=MINIMAL_PDF,
        )
        group_assets = {item["content_id"]: item for item in group["inline_assets"]}
        self.assertEqual(
            set(group_assets),
            {
                "emerald-hero-logo",
                "emerald-sig-logo",
                "emerald-sig-mail",
                "emerald-sig-globe",
                "emerald-sig-social",
            },
        )
        self.assertIn("cid:emerald-hero-logo", group["html"])
        self.assertIn("#071A14", group["html"])

    def test_optional_sections_render_or_omit_cleanly(self):
        bare = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(),
            portal_url="https://emerald-georisk.com/",
        )
        html = bare["html"]
        self.assertNotIn("HIGH RISK", html)
        self.assertNotIn("Overall Country Risk", html)
        self.assertNotIn("Incidents", html)
        self.assertNotIn(">MOVEMENT</span>", html)
        self.assertNotIn(">72H WATCH</span>", html)
        self.assertNotIn(">ACCESS</span>", html)
        self.assertNotIn("F8FAF9", html)
        self.assertNotIn("client portal", html)
        self.assertNotIn("You can also read or download past briefs", html)
        self.assertNotIn("You can also read or download past briefs", bare["text"])
        self.assertIn("KEY POINTS", html)
        self.assertIn("<ul", html)
        self.assertIn("<strong>Southern incursions continue -</strong>", html)
        self.assertIn("<strong>Senior arrest in Damascus -</strong>", html)
        self.assertNotIn("<strong>Southern incursions continue:</strong>", html)
        self.assertNotIn("Movement:", html)
        self.assertIn("KEY POINTS", bare["text"])
        self.assertIn("- Southern incursions continue - Israeli armour escorted bulldozers at Jubata al-Khashab.", bare["text"])
        self.assertIn("- Senior arrest in Damascus - Internal Security detained a former official.", bare["text"])

        rich = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(
                risk_rating="HIGH RISK",
                rating_badges=[
                    {"label": "1 SEVERE", "bg": "#111827", "border": "#4B5563"},
                    {"label": "10 HIGH", "bg": "#B91C1C"},
                    "3 MODERATE",
                ],
                window_label="09:30–09:30 Damascus · Unchanged",
                kpis=[
                    {"value": "14", "label": "Incidents (↓32%)", "color": "#071A14", "label_color": "#0E5A36"},
                    {"value": "0", "label": "Violent Deaths", "color": "#15803D", "label_color": "#4B5563"},
                    {"value": "4", "label": "Injured", "color": "#B45309", "label_color": "#4B5563"},
                    {"value": "4", "label": "Israeli Entries", "color": "#B91C1C", "label_color": "#4B5563"},
                ],
                movement="Daylight-only. Avoid Quneitra.",
                watch_72h="South tripwire.",
                access="Routes: 1 Open / 5 Caution / 2 Avoid",
            ),
            portal_url="https://emerald-georisk.com/",
        )
        rich_html = rich["html"]
        self.assertIn("Overall Country Risk - High", rich_html)
        self.assertIn("1 Severe, 10 High, 3 Moderate", rich_html)
        self.assertIn("14 incidents logged | 0 violent deaths | 4 injured | 4 israeli entries | 09:30–09:30 Damascus", rich_html)
        self.assertIn("border-left: 3px solid #B91C1C", rich_html)
        self.assertIn("background: #fafafa; padding: 10px 14px;", rich_html)
        self.assertIn("<strong>Movement -</strong> Daylight-only. Avoid Quneitra.", rich_html)
        self.assertNotIn("HIGH RISK", rich_html)
        self.assertNotIn("1 SEVERE", rich_html)
        self.assertNotIn("Incidents (↓32%)", rich_html)
        self.assertNotIn(">MOVEMENT</span>", rich_html)
        self.assertNotIn(">72H WATCH</span>", rich_html)
        self.assertNotIn(">ACCESS</span>", rich_html)
        self.assertNotIn("South tripwire.", rich_html)
        self.assertNotIn("Routes: 1 Open / 5 Caution / 2 Avoid", rich_html)
        self.assertNotIn("Movement:", rich_html)
        self.assertIn("Overall Country Risk - High | 1 Severe, 10 High, 3 Moderate", rich["text"])
        self.assertIn("14 incidents logged | 0 violent deaths | 4 injured | 4 israeli entries | 09:30–09:30 Damascus", rich["text"])
        self.assertIn("Movement - Daylight-only. Avoid Quneitra.", rich["text"])
        self.assertNotIn("Movement:", rich["text"])
        self.assertNotIn("cid:report-cover-p1", rich_html)
        self.assertNotIn("QUICK CONTEXT", rich_html)
        self.assertIn("KEY POINTS", rich_html)

    def test_inline_cover_uses_cid_quick_context_and_hyphens(self):
        jpeg = _tiny_jpeg()
        payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(
                risk_rating="HIGH RISK",
                movement="Daylight-only. Avoid Quneitra.",
                cover_image_base64=base64.b64encode(jpeg).decode("ascii"),
                cover_image_mime="image/jpeg",
                quick_context="Southern pressure continues: Israeli armour is active near Jubata al-Khashab.",
            ),
            portal_url="https://emerald-georisk.com/",
            pdf_bytes=MINIMAL_PDF,
            recipient_name="Dawn",
        )
        html = payload["html"]
        self.assertIn("Dear Dawn,", html)
        self.assertIn("We hope you and the team are all keeping well.", html)
        self.assertIn("Please kindly find attached <strong>Syria Daily Brief &ndash; 26 December 2026</strong>.", html)
        self.assertIn('src="cid:report-cover-p1"', html)
        self.assertIn('width="592"', html)
        self.assertIn("display:block;width:100%;max-width:592px;height:auto;border:0;", html)
        self.assertIn("border:1px solid #16362b;border-radius:6px;overflow:hidden;", html)
        self.assertIn("QUICK CONTEXT", html)
        self.assertIn("border-left:3px solid #1f6f54;background:#f6faf8;padding:12px 15px;", html)
        self.assertIn("<strong>Overall Country Risk - High</strong>", html)
        self.assertIn("Southern pressure continues - Israeli armour is active near Jubata al-Khashab.", html)
        self.assertIn("<strong>Movement -</strong> Daylight-only. Avoid Quneitra.", html)
        self.assertNotIn("KEY POINTS", html)
        self.assertNotIn("<ul", html)
        self.assertNotIn("Southern incursions continue", html)
        self.assertNotIn("Overall Country Risk:", html)
        self.assertNotIn("Movement:", html)
        self.assertIn("Please don't hesitate to contact us for any support needed for your operations.", html)
        self.assertIn(">Dawn</p>", html)
        self.assertIn("cid:emerald-sig-logo", html)
        self.assertNotIn("cid:emerald-hero-logo", html)
        self.assertNotIn("#071A14", html)
        self.assertNotIn("client portal", html)
        self.assertEqual(payload["bcc"], ["dmillyard@emerald-solutions.com"])
        self.assertEqual(payload["reply_to"], "dmillyard@emerald-solutions.com")
        assets = {item["content_id"]: item for item in payload["inline_assets"]}
        self.assertIn("report-cover-p1", assets)
        self.assertNotIn("emerald-hero-logo", assets)
        self.assertEqual(assets["report-cover-p1"]["filename"], "report-cover-p1.jpg")
        self.assertEqual(base64.b64decode(assets["report-cover-p1"]["content"]), jpeg)
        self.assertIn("QUICK CONTEXT", payload["text"])
        self.assertIn("Overall Country Risk - High", payload["text"])
        self.assertIn("Movement - Daylight-only. Avoid Quneitra.", payload["text"])
        self.assertNotIn("KEY POINTS", payload["text"])

        captured = {}

        def fake_post(url, headers=None, data=None, timeout=None):
            captured["body"] = json.loads(data)

            class Result:
                status_code = 200
                text = '{"id":"email_123"}'

            return Result()

        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            result = portal_mail.send_alert(
                recipients=["desk@example.test"],
                payload=payload,
                http_post=fake_post,
            )
        self.assertEqual(result["delivered"], 1)
        sent = captured["body"]["attachments"]
        cover = next(item for item in sent if item.get("content_id") == "report-cover-p1")
        self.assertEqual(cover["filename"], "report-cover-p1.jpg")
        self.assertTrue(any(item.get("filename") == "syria.pdf" and not item.get("content_id") for item in sent))

        png_payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(
                risk_rating="High",
                cover_image_base64=base64.b64encode(TINY_PNG).decode("ascii"),
                cover_image_mime="image/png",
            ),
            portal_url="https://emerald-georisk.com/",
        )
        png_assets = {item["content_id"]: item for item in png_payload["inline_assets"]}
        self.assertEqual(png_assets["report-cover-p1"]["filename"], "report-cover-p1.png")
        self.assertIn("Southern incursions continue - Israeli armour escorted bulldozers at Jubata al-Khashab.", png_payload["html"])
        self.assertNotIn("Southern incursions continue:", png_payload["html"])

    def test_pdf_page_one_renders_when_cover_image_is_omitted(self):
        payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(risk_rating="HIGH RISK", movement="Daylight-only."),
            portal_url="https://emerald-georisk.com/",
            pdf_bytes=_one_page_pdf(),
        )
        html = payload["html"]
        self.assertIn('src="cid:report-cover-p1"', html)
        self.assertIn("QUICK CONTEXT", html)
        self.assertNotIn("KEY POINTS", html)
        assets = {item["content_id"]: item for item in payload["inline_assets"]}
        cover = base64.b64decode(assets["report-cover-p1"]["content"])
        self.assertTrue(cover.startswith(b"\xff\xd8\xff"))
        self.assertGreater(len(cover), 500)

    def test_text_only_fallback_when_cover_cannot_be_built(self):
        payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(
                risk_rating="HIGH RISK",
                movement="Daylight-only. Avoid Quneitra.",
            ),
            portal_url="https://emerald-georisk.com/",
            pdf_bytes=MINIMAL_PDF,
        )
        html = payload["html"]
        self.assertNotIn("cid:report-cover-p1", html)
        self.assertNotIn("QUICK CONTEXT", html)
        self.assertIn("Overall Country Risk - High", html)
        self.assertIn("KEY POINTS", html)
        self.assertIn("<strong>Southern incursions continue -</strong>", html)
        self.assertIn("<strong>Movement -</strong> Daylight-only. Avoid Quneitra.", html)
        self.assertIn("Dear Subscriber,", html)
        self.assertIn("We hope you and the team are all keeping well.", html)
        assets = {item["content_id"] for item in payload["inline_assets"]}
        self.assertNotIn("report-cover-p1", assets)


class PortalEmailPublishTests(unittest.TestCase):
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

    def test_optional_metadata_is_stored_and_omitted_when_absent(self):
        created = self.client.post(
            "/api/v1/reports",
            data=json.dumps(
                {
                    "tenant": "emerald",
                    "region": "Syria",
                    "tier": "Daily Brief",
                    "report_date": "2026-12-26",
                    "title": "Syria daily",
                    "headlines": ["One", "Two", "Three"],
                    "status": "draft",
                    "notify_subscribers": False,
                    "filename": "syria-daily.pdf",
                    "pdf_base64": base64.b64encode(MINIMAL_PDF).decode("ascii"),
                    "risk_rating": "HIGH RISK",
                    "kpis": [{"value": "14", "label": "Incidents"}],
                    "movement": "Daylight-only.",
                    "watch_72h": "South.",
                    "access": "Routes open.",
                    "window_label": "09:30–09:30 Damascus",
                    "rating_badges": [{"label": "1 SEVERE", "bg": "#111827", "border": "#4B5563"}],
                }
            ),
            content_type="application/json",
            headers={"Authorization": "Bearer portal-test-api-key"},
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        stored = portal_store.get_report(created.get_json()["report_id"])
        self.assertEqual(stored["risk_rating"], "HIGH RISK")
        self.assertEqual(stored["kpis"][0]["value"], "14")
        self.assertEqual(stored["movement"], "Daylight-only.")
        payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=stored,
            portal_url="https://emerald-georisk.com/",
        )
        self.assertIn("Overall Country Risk - High", payload["html"])
        self.assertIn("<strong>Movement -</strong> Daylight-only.", payload["html"])
        self.assertNotIn("HIGH RISK", payload["html"])

        plain = self.client.post(
            "/api/v1/reports",
            data=json.dumps(
                {
                    "tenant": "emerald",
                    "region": "Iraq",
                    "tier": "Weekly Brief",
                    "report_date": "2026-12-26",
                    "title": "Iraq weekly",
                    "headlines": ["One"],
                    "status": "draft",
                    "notify_subscribers": False,
                    "filename": "iraq.pdf",
                    "pdf_base64": base64.b64encode(MINIMAL_PDF).decode("ascii"),
                }
            ),
            content_type="application/json",
            headers={"Authorization": "Bearer portal-test-api-key"},
        )
        self.assertEqual(plain.status_code, 201, plain.get_data(as_text=True))
        plain_report = portal_store.get_report(plain.get_json()["report_id"])
        self.assertNotIn("risk_rating", plain_report)
        self.assertNotIn("kpis", plain_report)
        plain_payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=plain_report,
            portal_url="https://emerald-georisk.com/",
        )
        self.assertEqual(plain_payload["subject"], "Emerald Solutions Iraq Weekly Brief – 26 December 2026")
        self.assertNotIn("HIGH RISK", plain_payload["html"])
        self.assertNotIn("Overall Country Risk", plain_payload["html"])
        self.assertNotIn(">MOVEMENT</span>", plain_payload["html"])
        self.assertNotIn("Movement -", plain_payload["html"])
        self.assertNotIn("cid:report-cover-p1", plain_payload["html"])
        self.assertIn("KEY POINTS", plain_payload["html"])

    def test_cover_image_and_quick_context_are_stored_for_publish(self):
        jpeg = _tiny_jpeg()
        created = self.client.post(
            "/api/v1/reports",
            data=json.dumps(
                {
                    "tenant": "emerald",
                    "region": "Syria",
                    "tier": "Daily Brief",
                    "report_date": "2026-12-26",
                    "title": "Syria daily",
                    "headlines": [
                        "Southern incursions continue: Israeli armour escorted bulldozers at Jubata al-Khashab.",
                        "Senior arrest in Damascus",
                        "Local disputes drive violence",
                    ],
                    "status": "draft",
                    "notify_subscribers": False,
                    "filename": "syria-daily.pdf",
                    "pdf_base64": base64.b64encode(MINIMAL_PDF).decode("ascii"),
                    "risk_rating": "HIGH RISK",
                    "movement": "Daylight-only.",
                    "quick_context": "Southern pressure continues: keep routes under review.",
                    "cover_image_base64": base64.b64encode(jpeg).decode("ascii"),
                    "cover_image_mime": "image/jpeg",
                }
            ),
            content_type="application/json",
            headers={"Authorization": "Bearer portal-test-api-key"},
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        report_id = created.get_json()["report_id"]
        stored = portal_store.get_report(report_id)
        self.assertEqual(stored["cover_image_mime"], "image/jpeg")
        self.assertEqual(stored["quick_context"], "Southern pressure continues: keep routes under review.")
        cover = portal_store.read_cover(report_id, "image/jpeg")
        self.assertIsNotNone(cover)
        self.assertEqual(cover[0], jpeg)
        public = created.get_json()["report"]
        self.assertNotIn("cover_image_base64", public)
        mail_report = dict(stored)
        mail_report["cover_image_base64"] = base64.b64encode(cover[0]).decode("ascii")
        payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=mail_report,
            portal_url="https://emerald-georisk.com/",
            pdf_bytes=MINIMAL_PDF,
        )
        self.assertIn("cid:report-cover-p1", payload["html"])
        self.assertIn("QUICK CONTEXT", payload["html"])
        self.assertIn("Southern pressure continues - keep routes under review.", payload["html"])
        self.assertNotIn("KEY POINTS", payload["html"])

        rendered = self.client.post(
            "/api/v1/reports",
            data=json.dumps(
                {
                    "tenant": "emerald",
                    "region": "Syria",
                    "tier": "Daily Brief",
                    "report_date": "2026-12-26",
                    "title": "Syria daily rendered",
                    "headlines": ["One", "Two", "Three"],
                    "status": "draft",
                    "notify_subscribers": False,
                    "filename": "syria-rendered.pdf",
                    "pdf_base64": base64.b64encode(_one_page_pdf()).decode("ascii"),
                    "risk_rating": "HIGH RISK",
                }
            ),
            content_type="application/json",
            headers={"Authorization": "Bearer portal-test-api-key"},
        )
        self.assertEqual(rendered.status_code, 201, rendered.get_data(as_text=True))
        rendered_id = rendered.get_json()["report_id"]
        rendered_cover = portal_store.read_cover(rendered_id)
        self.assertIsNotNone(rendered_cover)
        self.assertTrue(rendered_cover[0].startswith(b"\xff\xd8\xff"))
        self.assertEqual(portal_store.get_report(rendered_id)["cover_image_mime"], "image/jpeg")

        rejected = self.client.post(
            "/api/v1/reports",
            data=json.dumps(
                {
                    "tenant": "emerald",
                    "region": "Syria",
                    "tier": "Daily Brief",
                    "report_date": "2026-12-26",
                    "title": "Syria daily bad cover",
                    "headlines": ["One"],
                    "status": "draft",
                    "notify_subscribers": False,
                    "filename": "syria-bad.pdf",
                    "pdf_base64": base64.b64encode(MINIMAL_PDF).decode("ascii"),
                    "cover_image_base64": base64.b64encode(b"not-an-image").decode("ascii"),
                    "cover_image_mime": "image/jpeg",
                }
            ),
            content_type="application/json",
            headers={"Authorization": "Bearer portal-test-api-key"},
        )
        self.assertEqual(rejected.status_code, 400)

    def test_personalised_greeting_and_blank_name_fallback(self):
        named = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(),
            portal_url="https://emerald-georisk.com/",
            recipient_name="Dawn",
        )
        self.assertIn("Dear Dawn,", named["html"])
        self.assertIn("We hope you and the team are all keeping well.", named["html"])
        self.assertIn("Please kindly find attached <strong>Syria Daily Brief &ndash; 26 December 2026</strong>.", named["html"])
        self.assertIn("Dear Dawn,\n\nWe hope you and the team are all keeping well.\n\nPlease kindly find attached Syria Daily Brief – 26 December 2026.", named["text"])
        self.assertNotIn("Dear Dawn, we hope", named["html"])
        self.assertNotIn("Dear Dawn, we hope", named["text"])
        self.assertIn("Please don't hesitate to contact us for any support needed for your operations.", named["html"])
        self.assertIn("Please don't hesitate to contact us for any support needed for your operations.", named["text"])
        self.assertNotIn("client portal", named["html"])
        self.assertNotIn("client portal", named["text"])
        self.assertNotIn("Brief Brief", named["html"])

        titled = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(title="Syria Daily Brief – 26 December 2026"),
            portal_url="https://emerald-georisk.com/",
        )
        self.assertIn("Please kindly find attached <strong>Syria Daily Brief &ndash; 26 December 2026</strong>.", titled["html"])

        blank = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(),
            portal_url="https://emerald-georisk.com/",
            recipient_name="  ",
        )
        self.assertIn("Dear Subscriber,", blank["html"])
        self.assertIn("We hope you and the team are all keeping well.", blank["html"])
        self.assertIn("Please kindly find attached <strong>Syria Daily Brief &ndash; 26 December 2026</strong>.", blank["html"])
        self.assertIn("Dear Subscriber,\n\nWe hope you and the team are all keeping well.\n\nPlease kindly find attached Syria Daily Brief – 26 December 2026.", blank["text"])

        escaped = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(),
            portal_url="https://emerald-georisk.com/",
            recipient_name='Dawn <script>alert(1)</script>',
        )
        self.assertIn("Dear Dawn &lt;script&gt;alert(1)&lt;/script&gt;,", escaped["html"])
        self.assertIn("We hope you and the team are all keeping well.", escaped["html"])
        self.assertNotIn("<script>alert(1)</script>", escaped["html"])

    def test_subscriber_name_is_stored_updated_and_used_in_send(self):
        created = portal_store.upsert_subscriber(
            tenant="emerald",
            email="dawn@example.test",
            regions=["Syria"],
            tiers=["Daily Brief"],
            name="Dawn",
        )
        self.assertEqual(created["name"], "Dawn")
        updated = portal_store.upsert_subscriber(
            tenant="emerald",
            email="dawn@example.test",
            regions=["Syria"],
            tiers=["Daily Brief"],
            name="Dawn M",
        )
        self.assertEqual(updated["name"], "Dawn M")
        unnamed = portal_store.upsert_subscriber(
            tenant="emerald",
            email="desk@example.test",
            regions=["Syria"],
            tiers=["Daily Brief"],
        )
        self.assertEqual(unnamed.get("name") or "", "")

        payload = portal_mail.build_alert_email(
            tenant=TENANT,
            report=_report(),
            portal_url="https://emerald-georisk.com/",
        )
        captured = []

        def fake_post(url, headers=None, data=None, timeout=None):
            captured.append(json.loads(data))

            class Result:
                status_code = 200
                text = '{"id":"email_123"}'

            return Result()

        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            result = portal_mail.send_alert(
                recipients=["dawn@example.test", "desk@example.test"],
                payload=payload,
                http_post=fake_post,
                recipient_names={"dawn@example.test": "Dawn", "desk@example.test": ""},
            )
        self.assertEqual(result["delivered"], 2)
        by_to = {item["to"][0]: item for item in captured}
        self.assertIn("Dear Dawn,", by_to["dawn@example.test"]["html"])
        self.assertIn("We hope you and the team are all keeping well.", by_to["dawn@example.test"]["html"])
        self.assertIn("Dear Subscriber,", by_to["desk@example.test"]["html"])
        self.assertIn("We hope you and the team are all keeping well.", by_to["desk@example.test"]["html"])
        self.assertNotIn("Dear Dawn, we hope", by_to["dawn@example.test"]["html"])
        self.assertIn("Please kindly find attached <strong>Syria Daily Brief", by_to["desk@example.test"]["html"])
        self.assertNotIn("client portal", by_to["dawn@example.test"]["html"])

    def test_admin_can_save_subscriber_name(self):
        login = self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/portal/admin"},
            follow_redirects=False,
        )
        self.assertEqual(login.status_code, 302)
        saved = self.client.post(
            "/portal/api/admin/subscribers",
            data=json.dumps({
                "tenant": "emerald",
                "name": "Dawn",
                "email": "client@example.test",
                "regions": ["Syria"],
                "tiers": ["Daily Brief"],
                "active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        self.assertEqual(saved.get_json()["subscriber"]["name"], "Dawn")
        resaved = self.client.post(
            "/portal/api/admin/subscribers",
            data=json.dumps({
                "tenant": "emerald",
                "name": "Dawn M",
                "email": "client@example.test",
                "regions": ["Syria"],
                "tiers": ["Daily Brief"],
                "active": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(resaved.get_json()["subscriber"]["name"], "Dawn M")
        admin = self.client.get("/portal/admin")
        self.assertIn('name="name"', admin.get_data(as_text=True))
        self.assertIn("<th>Name</th>", admin.get_data(as_text=True))
