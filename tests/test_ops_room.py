"""Client operations room: viewer access, library visibility, and ingest."""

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
import portal_ops
import portal_ops_room
import serve_map
import portal_store
import portal_viewers

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x00\x03\x00\x01\x18\xdd\x8d\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}
FORBIDDEN = ("Claude", "Mapbox", "Intel Mapper", "Esri", "CARTO", "desk notes", "GMT")
FICTIONAL_ROOM = {
    "mode": "replace",
    "as_of": "2026-12-28T08:00:00Z",
    "callout": "Example callout for the operations room.",
    "areas": {
        "syria": {
            "rating": "HIGH",
            "summary": "Example Syria picture.",
            "vitals": [{"label": "Incidents", "value": "4", "delta": "Down 1", "delta_tone": "good"}],
        },
        "sudan": {"rating": "EXTREME", "summary": "Example Sudan picture."},
    },
    "assessments": {
        "saudi": {
            "area": "saudi",
            "title": "Example weekly assessment",
            "overall": "HIGH",
            "trend": "Stable",
            "next_update": "4 January 2027",
        }
    },
}
FICTIONAL_CLIENTS = {
    "clients": [
        {
            "name": "Northwind Logistics",
            "entity": "Emerald Solutions Syria",
            "areas": ["Syria", "Deir ez-Zor"],
            "aliases": ["Northwind"],
        },
        {
            "name": "Harbour Energy",
            "entity": "Emerald Solutions Syria",
            "areas": ["Syria"],
            "aliases": ["Harbour"],
        },
        {
            "name": "Cedar Advisory",
            "entity": "Emerald Solutions Syria",
            "areas": ["Syria"],
        },
        {"name": "Example Onboarding", "entity": "Emerald Solutions Group", "areas": []},
        {
            "name": "Weekly Reader",
            "entity": "Emerald Solutions Syria",
            "areas": ["Syria"],
            "group": "Weekly report recipients",
        },
    ]
}
FICTIONAL_PROPOSALS = {
    "proposals": [
        {
            "slug": "cedar-proposal",
            "kind": "proposal",
            "client_slug": "cedar-advisory",
            "client_name": "Cedar Advisory",
            "title": "Cedar proposal",
            "reference": "EX-SEC-001",
            "subtitle": "Example security support",
        },
        {
            "slug": "harbour-rfq",
            "kind": "rfq",
            "client_slug": "harbour-energy",
            "client_name": "Harbour Energy",
            "title": "Harbour RFQ",
            "subtitle": "Example site security",
        },
        {
            "slug": "northwind-rfq",
            "kind": "rfq",
            "client_slug": "northwind-logistics",
            "client_name": "Northwind Logistics",
            "title": "Northwind RFQ",
            "subtitle": "Example call-out security",
        },
    ]
}


class OpsRoomTests(unittest.TestCase):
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

    def _create_viewer(self, email: str = "boss@example.test", send_email: bool = False):
        return self.client.post(
            "/api/v1/viewers",
            data=json.dumps({"email": email, "display_name": "Boss", "send_email": send_email}),
            content_type="application/json",
            headers=API_HEADERS,
        )

    def _set_password(self, url: str, password: str = "viewer-test-password"):
        token = url.split("token=", 1)[1]
        opened = self.client.get("/portal/reset-password?token=" + token, follow_redirects=False)
        self.assertEqual(opened.status_code, 302)
        page = self.client.get("/portal/reset-password")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        marker = 'name="csrf_token" value="'
        start = html.index(marker) + len(marker)
        csrf = html[start : html.index('"', start)]
        return self.client.post(
            "/portal/reset-password",
            data={"password": password, "confirm": password, "csrf_token": csrf},
            follow_redirects=False,
        )

    def _load_fictional_content(self):
        room = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(FICTIONAL_ROOM),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(room.status_code, 200, room.get_data(as_text=True))
        clients = self.client.post(
            "/api/v1/ops-room/clients",
            data=json.dumps(FICTIONAL_CLIENTS),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(clients.status_code, 200, clients.get_data(as_text=True))
        proposals = self.client.post(
            "/api/v1/ops-room/proposals",
            data=json.dumps(FICTIONAL_PROPOSALS),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(proposals.status_code, 200, proposals.get_data(as_text=True))

    def _upload(self, **overrides):
        meta = {
            "tenant": "emerald",
            "title": "Example Province Daily Brief",
            "region": "Syria",
            "doc_type": "daily",
            "document_date": "2026-12-28",
            "filename": "example.pdf",
        }
        meta.update(overrides)
        data = dict(meta)
        data["file"] = (io.BytesIO(MINIMAL_PDF), meta["filename"])
        return self.client.post("/api/v1/library", data=data, headers=API_HEADERS)

    def test_anonymous_cannot_open_operations_room(self):
        page = self.client.get("/operations")
        self.assertEqual(page.status_code, 302)
        self.assertIn("/portal/login", page.headers.get("Location", ""))
        api = self.client.get("/portal/api/operations")
        self.assertEqual(api.status_code, 401)

    def test_client_cannot_open_operations_room(self):
        self._login("client@example.test", "client-test-password", "/portal/emerald")
        self.assertEqual(self.client.get("/operations").status_code, 403)
        self.assertEqual(self.client.get("/portal/api/operations").status_code, 403)

    def test_create_viewer_returns_set_password_link_without_email(self):
        with patch("portal_mail.send_password_reset") as mocked:
            created = self._create_viewer()
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        body = created.get_json()
        self.assertTrue(body["ok"])
        self.assertIn("/portal/reset-password?token=", body["set_password_url"])
        self.assertFalse(body["email_sent"])
        mocked.assert_not_called()

    def test_viewer_lands_on_operations_room_and_cannot_reach_admin(self):
        created = self._create_viewer().get_json()
        saved = self._set_password(created["set_password_url"])
        self.assertEqual(saved.status_code, 302)
        signed = self._login("boss@example.test", "viewer-test-password")
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/operations"))
        room = self.client.get("/operations")
        self.assertEqual(room.status_code, 200)
        html = room.get_data(as_text=True)
        self.assertIn("Client operations room", html)
        self.assertIn("Daily risk ring", html)
        self.assertIn("/static/portal/brand/emerald-georiskglobal-light.webp", html)
        self.assertIn("/static/portal/ivory.css", html)
        self.assertIn('alt="Emerald GeoRiskGlobal"', html)
        self.assertNotIn("emerald-solutions-group-logo", html)
        for banned in FORBIDDEN:
            self.assertNotIn(banned, html)
        self.assertEqual(self.client.post("/api/v1/reports", json={"title": "Nope"}).status_code, 403)

    def test_viewer_can_open_backend_pages_and_read_apis(self):
        uploaded = self._upload()
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        document_id = uploaded.get_json()["document"]["id"]
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        signed = self._login("boss@example.test", "viewer-test-password", "/portal/admin")
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/portal/admin"))
        for path in (
            "/admin",
            "/admin/ops",
            "/admin/reports",
            "/admin/dispatch",
            "/admin/library",
            f"/admin/library/{document_id}",
            "/portal/admin",
            "/portal/admin/ops",
            "/portal/admin/reports",
            "/portal/admin/dispatch",
            "/portal/admin/library",
            f"/portal/admin/library/{document_id}",
        ):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200, path)
        admin_html = self.client.get("/admin").get_data(as_text=True)
        self.assertIn("Operations room", admin_html)
        self.assertIn("admin-readonly.js", admin_html)
        for path in (
            "/portal/api/admin/overview",
            "/portal/api/admin/ops",
            "/portal/api/admin/dispatch",
            "/portal/api/admin/records",
            "/portal/api/admin/library",
            f"/portal/api/admin/library/{document_id}",
            f"/api/v1/library/{document_id}/file",
            "/api/v1/library",
            "/api/v1/portal-records",
            "/portal/api/admin/viewers",
            "/portal/api/admin/operations/clients",
            "/portal/api/admin/operations/proposals",
            "/portal/api/admin/operations/library",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
        self.assertEqual(self.client.post("/api/v1/reports", json={"title": "Nope"}).status_code, 403)
        self.assertEqual(self.client.post("/portal/api/admin/settings", json={"bcc_email": "x@example.test"}).status_code, 403)
        self.assertEqual(self.client.post("/portal/api/admin/subscribers", json={"email": "x@example.test"}).status_code, 403)
        self.assertEqual(self.client.delete("/portal/api/admin/subscribers/missing").status_code, 403)
        self.assertEqual(
            self.client.post("/portal/api/admin/library", data={"title": "Nope"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/portal/api/admin/viewers",
                data=json.dumps({"email": "other@example.test"}),
                content_type="application/json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/portal/api/admin/operations/library/{document_id}",
                data=json.dumps({"hidden": True}),
                content_type="application/json",
            ).status_code,
            403,
        )
        self.assertEqual(self.client.put("/api/v1/portal-records", json={"sent_items": []}).status_code, 403)
        room = self.client.get("/operations").get_data(as_text=True)
        self.assertIn('href="/admin"', room)
        self.assertIn("Operator view", room)
        self.assertNotIn("Back-end", room)

    def test_country_report_tabs_are_on_the_operations_room(self):
        daily = self._upload(title="Example Syria daily", region="Syria", doc_type="daily", filename="daily.pdf")
        weekly = self._upload(title="Example Syria weekly", region="Syria", doc_type="weekly", filename="weekly.pdf")
        monthly = self._upload(title="Example Syria monthly", region="Syria", doc_type="monthly", filename="monthly.pdf")
        assessment = self._upload(
            title="Example Syria threat assessment",
            region="Syria",
            doc_type="risk assessment",
            filename="assessment.pdf",
        )
        other = self._upload(title="Example Iraq daily", region="Iraq", doc_type="daily", filename="iraq.pdf")
        for uploaded in (daily, weekly, monthly, assessment, other):
            self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        html = self.client.get("/operations").get_data(as_text=True)
        self.assertIn('data-country-report="daily"', html)
        self.assertIn('data-country-report="weekly"', html)
        self.assertIn('data-country-report="monthly"', html)
        self.assertIn("Country Threat and Risk Assessment", html)
        js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        self.assertIn("renderCountryReports", js)
        self.assertIn("open_path", js)
        listing = self.client.get("/portal/api/operations/library?region=Syria&type=daily&page_size=40").get_json()
        titles = [item["title"] for item in listing["documents"]]
        self.assertIn("Example Syria daily", titles)
        self.assertNotIn("Example Iraq daily", titles)
        weekly_list = self.client.get("/portal/api/operations/library?region=Syria&type=weekly").get_json()
        self.assertIn("Example Syria weekly", [item["title"] for item in weekly_list["documents"]])
        monthly_list = self.client.get("/portal/api/operations/library?region=Syria&type=monthly").get_json()
        self.assertIn("Example Syria monthly", [item["title"] for item in monthly_list["documents"]])
        risk_list = self.client.get("/portal/api/operations/library?region=Syria&type=risk%20assessment").get_json()
        risk_docs = risk_list["documents"]
        self.assertTrue(risk_docs)
        self.assertEqual(risk_docs[0]["open_path"], "/operations/reports/" + risk_docs[0]["id"])
        opened = self.client.get(risk_docs[0]["open_path"])
        self.assertEqual(opened.status_code, 200)

    def test_request_assessment_and_commercial_model_show_verified_rates(self):
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        html = self.client.get("/operations").get_data(as_text=True)
        self.assertIn("Commercial model", html)
        self.assertIn('data-view="commercial"', html)
        self.assertIn("Basic trip assessment", html)
        self.assertIn("£600", html)
        self.assertIn("Full country or deployment assessment", html)
        self.assertIn("£1,800–£2,400", html)
        self.assertIn("From £2,500", html)
        self.assertIn("£650/day", html)
        self.assertIn("Urgent 24-hour turnaround", html)
        self.assertIn("Existing subscriber (-10% off custom risk assessments)", html)
        self.assertIn("Pay per assessment · Checkout preview", html)
        self.assertIn("£250/month", html)
        self.assertIn("£500/month", html)
        self.assertIn("£1,000/month", html)
        self.assertIn("From £2,000/month", html)
        self.assertIn("RANE Worldview Essential", html)
        self.assertIn("Solace Global Intelligence Plus", html)
        self.assertIn("Sibylline World Risk Register", html)
        self.assertIn("Dataminr", html)
        self.assertIn("Seerist", html)
        self.assertIn("Independent UK security consultants", html)
        commercial = self.client.get("/operations/commercial")
        self.assertEqual(commercial.status_code, 200)
        self.assertIn("Commercial model", commercial.get_data(as_text=True))
        js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        self.assertIn("requestQuote", js)
        self.assertIn("Checkout preview", js)
        self.assertIn("/operations/commercial", js)

    def test_admin_can_open_operations_room(self):
        self._load_fictional_content()
        self._login("dawn@example.test", "admin-test-password")
        page = self.client.get("/operations")
        self.assertEqual(page.status_code, 200)
        payload = self.client.get("/portal/api/operations").get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["area_data"]["syria"]["rating"], "HIGH")
        self.assertEqual(payload["area_data"]["sudan"]["rating"], "EXTREME")
        self.assertEqual(payload["assessments"]["saudi"]["overall"], "HIGH")
        self.assertTrue(payload["area_data"]["syria"]["vitals"])
        self.assertNotIn("platform", payload)
        blob = json.dumps(payload)
        self.assertNotIn("@", blob)
        for banned in FORBIDDEN:
            self.assertNotIn(banned, blob)

    def test_library_defaults_to_all_documents_and_hides_on_toggle(self):
        general = self._upload(title="General Syria Daily", client="")
        named = self._upload(title="Northwind Syria Daily", client="Northwind", filename="northwind.pdf")
        self.assertEqual(general.status_code, 201, general.get_data(as_text=True))
        self.assertEqual(named.status_code, 201, named.get_data(as_text=True))
        named_id = named.get_json()["document"]["id"]
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        listing = self.client.get("/portal/api/operations/library").get_json()
        titles = [item["title"] for item in listing["documents"]]
        self.assertIn("General Syria Daily", titles)
        self.assertIn("Northwind Syria Daily", titles)
        clients = [item["client"] for item in listing["clients"]]
        self.assertIn("Northwind", clients)
        opened = self.client.get(f"/portal/api/operations/library/{named_id}/file")
        self.assertEqual(opened.status_code, 200)
        hidden = self.client.post(
            f"/portal/api/admin/operations/library/{named_id}",
            data=json.dumps({"hidden": True}),
            content_type="application/json",
        )
        self.assertEqual(hidden.status_code, 403)
        self.client.post("/portal/logout")
        self._login("dawn@example.test", "admin-test-password")
        toggled = self.client.post(
            f"/portal/api/admin/operations/library/{named_id}",
            data=json.dumps({"hidden": True}),
            content_type="application/json",
        )
        self.assertEqual(toggled.status_code, 200)
        self.client.post("/portal/logout")
        self._login("boss@example.test", "viewer-test-password")
        listing = self.client.get("/portal/api/operations/library").get_json()
        titles = [item["title"] for item in listing["documents"]]
        self.assertIn("General Syria Daily", titles)
        self.assertNotIn("Northwind Syria Daily", titles)
        refused = self.client.get(f"/portal/api/operations/library/{named_id}/file")
        self.assertEqual(refused.status_code, 404)

    def test_disabled_viewer_cannot_sign_in(self):
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        disabled = self.client.post(
            f"/api/v1/viewers/{created['viewer']['id']}/disable",
            headers=API_HEADERS,
        )
        self.assertEqual(disabled.status_code, 200)
        signed = self._login("boss@example.test", "viewer-test-password")
        self.assertEqual(signed.status_code, 302)
        self.assertIn("error=1", signed.headers.get("Location", ""))

    def test_ops_room_ingest_requires_api_key(self):
        denied = self.client.post("/api/v1/ops-room", json={"callout": "Nope"})
        self.assertEqual(denied.status_code, 401)
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps({"mode": "merge", "callout": "Updated callout for the operations room."}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/operations").get_json()
        self.assertEqual(payload["callout"], "Updated callout for the operations room.")

    def test_rating_map_and_sanitizer(self):
        self.assertEqual(portal_ops_room.map_rating("Extreme / Critical"), "EXTREME")
        self.assertEqual(portal_ops_room.map_rating("Elevated"), "MEDIUM")
        self.assertEqual(portal_ops_room.map_rating("Caution"), "MEDIUM")
        cleaned = portal_ops_room.sanitize_text("Contact desk@example.com about desk notes at 09:00 GMT")
        self.assertNotIn("@", cleaned)
        self.assertNotIn("desk notes", cleaned.lower())
        self.assertNotIn("GMT", cleaned)
        self.assertIn("09:00 UK", cleaned)
        self.assertEqual(portal_ops_room.sanitize_text("Times are shown in GMT."), "Times are shown in UK time.")

    def test_client_section_hides_other_clients_documents(self):
        self._load_fictional_content()
        self._upload(title="General Syria Daily", client="")
        self._upload(title="Northwind Syria Daily", client="Northwind", filename="northwind.pdf")
        self._upload(title="Harbour Syria Daily", client="Harbour Energy", filename="harbour.pdf")
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        section = self.client.get("/portal/api/operations/clients/northwind-logistics").get_json()
        titles = [item["title"] for item in section["documents"]]
        self.assertIn("Northwind Syria Daily", titles)
        self.assertIn("General Syria Daily", titles)
        self.assertNotIn("Harbour Syria Daily", titles)
        directory = self.client.get("/portal/api/operations/clients").get_json()
        names = [item["name"] for item in directory["clients"]]
        weekly = [item["name"] for item in directory["weekly_recipients"]]
        self.assertIn("Northwind Logistics", names)
        self.assertIn("Weekly Reader", weekly)
        self.assertNotIn("Weekly Reader", names)
        onboarding = self.client.get("/portal/api/operations/clients/example-onboarding").get_json()
        self.assertTrue(onboarding["onboarding"])

    def test_library_accepts_additional_regions(self):
        uploaded = self._upload(title="Cuba weekly", region="Cuba", doc_type="weekly", filename="cuba.pdf")
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        mali = self._upload(title="Mali corridor brief", region="Mali & Côte d'Ivoire", filename="mali.pdf")
        self.assertEqual(mali.status_code, 201, mali.get_data(as_text=True))
        sitrep = self._upload(
            title="Example Cuba situation report",
            region="Cuba",
            doc_type="sitrep",
            filename="cuba-sitrep.pdf",
        )
        self.assertEqual(sitrep.status_code, 201, sitrep.get_data(as_text=True))
        self.assertEqual(sitrep.get_json()["document"]["doc_type"], "situation report")
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "cuba": {
                            "rating": "HIGH",
                            "rating_note": "Provisional",
                            "summary": "Example Cuba picture.",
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
        self.assertIn({"id": "cuba", "name": "Cuba"}, payload["areas"])
        self.assertEqual(payload["area_data"]["cuba"]["rating"], "HIGH")
        slots = [item for item in payload["country_slots"] if item["country"] == "Cuba"]
        labels = {item["label"]: item["status"] for item in slots}
        self.assertEqual(labels["Situation report"], "Issued")
        self.assertEqual(labels["Risk assessment"], "Not yet issued")

    def test_admin_can_save_a_client_through_the_api(self):
        saved = self.client.post(
            "/api/v1/ops-room/clients",
            data=json.dumps({"name": "Example Client", "entity": "Emerald Solutions Group", "areas": ["Cuba"]}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        self.assertEqual(saved.get_json()["client"]["slug"], "example-client")

    def test_proposals_are_visible_to_viewer_and_hidden_from_clients(self):
        self._load_fictional_content()
        anonymous = self.client.get("/portal/api/operations/proposals")
        self.assertEqual(anonymous.status_code, 401)
        self._login("client@example.test", "client-test-password", "/portal/emerald")
        self.assertEqual(self.client.get("/portal/api/operations/proposals").status_code, 403)
        self.client.post("/portal/logout")
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        payload = self.client.get("/portal/api/operations/proposals").get_json()
        titles = [item["title"] for item in payload["proposals"]]
        self.assertEqual(titles, ["Cedar proposal", "Harbour RFQ", "Northwind RFQ"])
        for item in payload["proposals"]:
            self.assertTrue(item["documents_to_follow"])
            self.assertEqual(item["follow_message"], "Documents to follow")
            self.assertEqual(item["status"], "")
            self.assertEqual(item["key_dates"], [])
        cedar = self.client.get("/portal/api/operations/clients/cedar-advisory").get_json()
        self.assertEqual(cedar["proposals"][0]["reference"], "EX-SEC-001")
        denied = self.client.post(
            "/api/v1/ops-room/proposals",
            data=json.dumps({"slug": "cedar-proposal", "title": "Cedar proposal", "summary": "Nope"}),
            content_type="application/json",
        )
        self.assertEqual(denied.status_code, 403)

    def test_admin_and_api_can_update_a_proposal_and_attach_a_document(self):
        self._load_fictional_content()
        uploaded = self._upload(title="Cedar proposal pack", doc_type="proposal", filename="cedar.pdf")
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        document_id = uploaded.get_json()["document"]["id"]
        saved = self.client.post(
            "/api/v1/ops-room/proposals",
            data=json.dumps(
                {
                    "slug": "cedar-proposal",
                    "title": "Cedar proposal",
                    "kind": "proposal",
                    "client_slug": "cedar-advisory",
                    "summary": "Example security support.",
                    "document_ids": [document_id],
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        proposal = saved.get_json()["proposal"]
        self.assertFalse(proposal["documents_to_follow"])
        self.assertEqual(proposal["documents"][0]["document_id"], document_id)
        rfq = self._upload(title="Northwind RFQ pack", doc_type="rfq", filename="northwind-rfq.pdf")
        self.assertEqual(rfq.status_code, 201, rfq.get_data(as_text=True))

    def test_runtime_load_keeps_client_logo_private(self):
        empty = self.client.get("/api/v1/ops-room/clients", headers=API_HEADERS).get_json()
        self.assertEqual(empty["clients"], [])
        self._load_fictional_content()
        uploaded = self.client.post(
            "/api/v1/ops-room/clients/northwind-logistics/logo",
            data={"file": (io.BytesIO(MINIMAL_PNG), "northwind.png")},
            headers=API_HEADERS,
        )
        self.assertEqual(uploaded.status_code, 200, uploaded.get_data(as_text=True))
        self.assertEqual(
            uploaded.get_json()["client"]["logo"],
            "/portal/api/operations/clients/northwind-logistics/logo",
        )
        self.assertEqual(self.client.get("/portal/api/operations/clients/northwind-logistics/logo").status_code, 401)
        self._login("client@example.test", "client-test-password", "/portal/emerald")
        self.assertEqual(self.client.get("/portal/api/operations/clients/northwind-logistics/logo").status_code, 403)
        self.client.post("/portal/logout")
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        logo = self.client.get("/portal/api/operations/clients/northwind-logistics/logo")
        self.assertEqual(logo.status_code, 200)
        self.assertEqual(logo.mimetype, "image/png")
        self.assertTrue(logo.data.startswith(b"\x89PNG"))

    def test_proposal_pack_keeps_nested_items_dates_and_categories(self):
        self._load_fictional_content()
        uploaded = self._upload(title="Example technical proposal", doc_type="proposal", filename="example-proposal.pdf")
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        document_id = uploaded.get_json()["document"]["id"]
        sheet = self.client.post(
            "/api/v1/library",
            data={
                "tenant": "emerald",
                "title": "Example pricing workbook",
                "region": "Syria",
                "doc_type": "proposal",
                "document_date": "2026-12-28",
                "filename": "example-pricing.xlsx",
                "file": (io.BytesIO(b"PK\x03\x04example"), "example-pricing.xlsx"),
            },
            headers=API_HEADERS,
        )
        self.assertEqual(sheet.status_code, 201, sheet.get_data(as_text=True))
        sheet_id = sheet.get_json()["document"]["id"]
        saved = self.client.post(
            "/api/v1/ops-room/proposals",
            data=json.dumps(
                {
                    "sections": [
                        {
                            "id": "northwind",
                            "client": "Northwind Logistics",
                            "title": "Northwind proposal pack",
                            "summary": "Example pack with two items.",
                            "items": [
                                {
                                    "id": "northwind-call-out",
                                    "title": "Example call-out services",
                                    "commercial_headline": "Example monthly readiness rate.",
                                    "key_dates": [{"date": "4 January 2027", "event": "Example submission date"}],
                                    "scope_of_services": ["Example escort service"],
                                    "documents": [
                                        {
                                            "title": "Example technical proposal",
                                            "category": "Technical proposal",
                                            "document_id": document_id,
                                        },
                                        {
                                            "title": "Example pricing workbook",
                                            "category": "Pricing",
                                            "document_id": sheet_id,
                                        },
                                    ],
                                },
                                {
                                    "id": "northwind-mobilisation",
                                    "title": "Example pre-mobilisation note",
                                    "commercial_note": "No prices are stated.",
                                    "documents": [
                                        {"title": "Example assessment", "category": "Risk assessment"}
                                    ],
                                },
                            ],
                        }
                    ]
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        payload = self.client.get("/portal/api/operations/proposals").get_json()
        section = next(item for item in payload["proposals"] if item["slug"] == "northwind")
        self.assertEqual(section["title"], "Northwind proposal pack")
        self.assertEqual(len(section["items"]), 2)
        first = section["items"][0]
        self.assertEqual(first["commercial_headline"], "Example monthly readiness rate.")
        self.assertEqual(first["key_dates"][0]["event"], "Example submission date")
        categories = [group["category"] for group in first["document_groups"]]
        self.assertEqual(categories, ["Technical proposal", "Pricing"])
        self.assertTrue(first["document_groups"][0]["documents"][0]["uploaded"])
        self.assertEqual(section["items"][1]["commercial_note"], "No prices are stated.")
        self.assertFalse(section["items"][1]["documents"][0]["uploaded"])
        for item in section["items"]:
            for document in item["documents"]:
                self.assertNotIn("file", document)
                self.assertNotIn("view_pdf", document)
        section_view = self.client.get("/portal/api/operations/clients/northwind-logistics").get_json()
        self.assertEqual(section_view["proposals"][0]["slug"], "northwind")

    def test_proposal_documents_stay_out_of_the_report_library(self):
        self._load_fictional_content()
        report = self._upload(title="Example daily report", filename="daily.pdf")
        linked = self._upload(title="Example linked brief", filename="linked.pdf")
        proposal = self._upload(title="Example proposal file", doc_type="proposal", filename="proposal.pdf")
        rfq = self._upload(title="Example rfq file", doc_type="rfq", filename="rfq.pdf")
        linked_id = linked.get_json()["document"]["id"]
        proposal_id = proposal.get_json()["document"]["id"]
        saved = self.client.post(
            "/api/v1/ops-room/proposals",
            data=json.dumps(
                {
                    "slug": "northwind-rfq",
                    "title": "Northwind RFQ",
                    "kind": "rfq",
                    "client_slug": "northwind-logistics",
                    "documents": [{"title": "Example linked brief", "category": "Brief", "document_id": linked_id}],
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        listing = self.client.get("/portal/api/operations/library?page_size=100").get_json()
        titles = [item["title"] for item in listing["documents"]]
        self.assertIn("Example daily report", titles)
        self.assertNotIn("Example linked brief", titles)
        self.assertNotIn("Example proposal file", titles)
        self.assertNotIn("Example rfq file", titles)
        section = self.client.get("/portal/api/operations/clients/northwind-logistics").get_json()
        section_titles = [item["title"] for item in section["documents"]]
        self.assertNotIn("Example linked brief", section_titles)
        self.assertNotIn("Example proposal file", section_titles)
        opened = self.client.get("/portal/api/operations/library/" + proposal_id)
        self.assertEqual(opened.status_code, 200)
        self.assertEqual(opened.get_json()["document"]["title"], "Example proposal file")
        self.assertEqual(report.status_code, 201)
        self.assertEqual(rfq.status_code, 201)

    def test_viewer_can_open_a_report_beyond_the_first_library_page(self):
        ids = []
        for index in range(45):
            uploaded = self._upload(
                title="Archive report %02d" % index,
                filename="archive-%02d.pdf" % index,
                document_date="2026-11-%02d" % ((index % 28) + 1),
            )
            self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
            ids.append(uploaded.get_json()["document"]["id"])
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        first = self.client.get("/portal/api/operations/library?page=1&page_size=40").get_json()
        second = self.client.get("/portal/api/operations/library?page=2&page_size=40").get_json()
        self.assertEqual(first["count"], 45)
        self.assertEqual(len(first["documents"]), 40)
        self.assertEqual(len(second["documents"]), 5)
        later_id = second["documents"][0]["id"]
        self.assertNotIn(later_id, [item["id"] for item in first["documents"]])
        detail = self.client.get("/portal/api/operations/library/" + later_id)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.get_json()["document"]["id"], later_id)
        self.assertEqual(self.client.get("/portal/api/operations/library/" + later_id + "/file").status_code, 200)

    def test_operations_payload_exposes_brief_headlines_and_live_feed_events(self):
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "syria": {
                            "rating": "HIGH",
                            "headlines": [
                                {
                                    "title": "Example verified corridor finding",
                                    "detail": "Fictional desk headline for the ticker.",
                                    "source": "Daily brief",
                                }
                            ],
                        },
                        "sudan": {
                            "rating": "EXTREME",
                            "headlines": [
                                {
                                    "title": "Example verified aid-route finding",
                                    "detail": "Fictional Sudan desk headline for the ticker.",
                                    "source": "Daily brief",
                                }
                            ],
                        },
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        features = [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [36.3, 33.5]},
                "properties": {
                    "title": "Example live checkpoint clash",
                    "summary": "Fictional live map security incident.",
                    "category": "Security",
                    "country": "Syria",
                    "location_name": "Example City",
                    "severity": "HIGH",
                    "timestamp": "2026-12-28T09:00:00Z",
                    "source_name": "Example live desk",
                    "source": "https://example.test/live-syria",
                },
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [32.5, 15.5]},
                "properties": {
                    "title": "Example live market clash",
                    "summary": "Fictional armed clash at the market.",
                    "category": "Conflict",
                    "country": "Sudan",
                    "location_name": "Example Town",
                    "severity": "EXTREME",
                    "timestamp": "2026-12-28T10:00:00Z",
                    "source_name": "Example live desk",
                    "source_url": "https://example.test/live-sudan",
                },
            },
        ]
        self._login("dawn@example.test", "admin-test-password")
        with patch("portal_ops._live_features_from_payload", return_value=features), patch(
            "serve_map.data_response", return_value={"features": features, "last_polled_at": "2026-12-28T10:05:00Z"}
        ):
            payload = self.client.get("/portal/api/operations").get_json()
        self.assertEqual(payload["area_data"]["syria"]["headlines"][0]["title"], "Example verified corridor finding")
        self.assertEqual(payload["area_data"]["syria"]["headlines"][0]["source"], "Daily brief")
        self.assertEqual(payload["area_data"]["sudan"]["headlines"][0]["title"], "Example verified aid-route finding")
        live_events = (payload.get("live") or {}).get("events") or []
        live_titles = [item["title"] for item in live_events]
        self.assertIn("Example live checkpoint clash", live_titles)
        self.assertIn("Example live market clash", live_titles)
        syria_live = next(item for item in live_events if item["title"] == "Example live checkpoint clash")
        self.assertIn("syria", syria_live["areas"])
        self.assertEqual(syria_live["country"], "Syria")
        self.assertEqual(syria_live["rating"], "HIGH")
        self.assertEqual(syria_live["source_url"], "https://example.test/live-syria")
        self.assertEqual(portal_ops.live_source_url({"source": "https://example.test/from-source"}), "https://example.test/from-source")
        self.assertEqual(portal_ops.live_source_url({"source": "Example desk"}), "")
        sudan_live = next(item for item in live_events if item["title"] == "Example live market clash")
        self.assertIn("sudan", sudan_live["areas"])
        self.assertEqual(sudan_live["rating"], "EXTREME")
        js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        self.assertIn(".live || {}).events", js)
        self.assertIn("setInterval(load, 30000)", js)
        portal_ops.clear_live_cache()
        populated = {
            "ok": True,
            "events": [{"id": "keep-1", "title": "Keep this live item", "areas": ["syria"]}],
            "operational": [],
            "last_polled_at": "2026-12-28T10:05:00Z",
        }
        portal_ops._LAST_GOOD_LIVE = populated
        with patch("portal_ops._build_live_reported_events", return_value={"ok": True, "events": [], "operational": [], "last_polled_at": ""}):
            kept = portal_ops.live_reported_events(limit=80)
        self.assertEqual(kept["events"][0]["title"], "Keep this live item")
        self.assertTrue(kept.get("kept_previous"))

    def test_headline_ticker_uses_only_live_map_feed_items(self):
        self._login("dawn@example.test", "admin-test-password")
        js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        ticker_start = js.find("function renderHeadlineTicker")
        ticker_end = js.find("function renderHeadlines")
        self.assertGreater(ticker_start, 0)
        self.assertGreater(ticker_end, ticker_start)
        ticker_fn = js[ticker_start:ticker_end]
        band_fn = js[js.find("function collectHeadlineBandItems"):ticker_start]
        self.assertIn("collectHeadlineBandItems", ticker_fn)
        self.assertIn("collectLiveFeedTickerItems", band_fn)
        self.assertIn("headlines", band_fn)
        self.assertIn("Desk", band_fn)
        self.assertNotIn("collectVerifiedBriefHeadlines", ticker_fn)
        self.assertNotIn("interleaveTickerRows", ticker_fn)
        self.assertNotIn("No new live items", ticker_fn)
        cards_fn = js[ticker_end:js.find("function renderWatch")]
        self.assertIn('collect("headlines")', cards_fn)
        html = self.client.get("/operations").get_data(as_text=True)
        self.assertIn("headline-ticker", html)
        self.assertIn("Top headlines", html)
        self.assertIn("Verified desk findings", html)

    def test_live_maps_keep_security_incidents_and_drop_non_security_items(self):
        kept = [
            {"title": "Armed attack on a checkpoint", "category": "Security", "country": "Syria"},
            {"title": "Clash reported near the town", "category": "Conflict", "country": "Syria"},
            {"title": "Protest march in the capital", "category": "Protest", "country": "Syria"},
            {"title": "Arrest after a raid", "category": "Crime", "country": "Syria"},
        ]
        dropped = [
            {"title": "Airport status update", "category": "Travel", "country": "Syria"},
            {"title": "NOTAM issued for the flight region", "category": "Advisory", "country": "Syria"},
            {"title": "Travel advisory remains in place", "category": "Advisory", "country": "Syria"},
            {"title": "Water outage in two districts", "category": "Infrastructure", "country": "Syria"},
            {"title": "Funeral procession held downtown", "category": "Politics", "country": "Syria"},
            {"title": "Weather warning for heavy rain", "category": "Weather", "country": "Syria"},
            {"title": "Extreme heat warning for inland districts", "category": "Weather", "country": "Syria"},
            {"title": "Cold snap forecast overnight", "category": "Weather", "country": "Syria"},
            {"title": "Fog reducing visibility on the coastal road", "category": "Weather", "country": "Syria"},
            {"title": "Earthquake struck the northern hills", "category": "Seismic", "country": "Syria"},
            {"title": "Flooding after the river burst its banks", "category": "Disaster", "country": "Syria"},
        ]
        for item in kept:
            self.assertTrue(portal_ops.is_security_live_event(item), item["title"])
        for item in dropped:
            self.assertFalse(portal_ops.is_security_live_event(item), item["title"])

        features = []
        for index, item in enumerate(kept + dropped):
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [36.3, 33.5]},
                    "properties": {
                        **item,
                        "location_name": "Example City",
                        "timestamp": "2026-12-28T08:00:00Z",
                        "source_url": "https://example.test/event-%s" % index,
                    },
                }
            )
        with patch("portal_ops._live_features_from_payload", return_value=features), patch(
            "serve_map.data_response", return_value={"features": features}
        ):
            live = portal_ops.live_reported_events(limit=40)
        titles = [item["title"] for item in live["events"]]
        for item in kept:
            self.assertIn(item["title"], titles)
        for item in dropped:
            self.assertNotIn(item["title"], titles)
        live_operational = {item["title"]: item.get("section") for item in live.get("operational") or []}
        self.assertEqual(live_operational.get("Weather warning for heavy rain"), "weather")
        self.assertEqual(live_operational.get("Extreme heat warning for inland districts"), "weather")
        self.assertEqual(live_operational.get("Cold snap forecast overnight"), "weather")
        self.assertEqual(live_operational.get("Fog reducing visibility on the coastal road"), "weather")
        self.assertEqual(live_operational.get("Earthquake struck the northern hills"), "disasters")
        self.assertEqual(live_operational.get("Flooding after the river burst its banks"), "disasters")

        sanitized = portal_ops_room._sanitize_live(
            {"ok": True, "events": kept + dropped}
        )
        sanitized_titles = [item["title"] for item in sanitized["events"]]
        for item in kept:
            self.assertIn(item["title"], sanitized_titles)
        for item in dropped:
            self.assertNotIn(item["title"], sanitized_titles)
        operational_titles = [item["title"] for item in sanitized.get("operational") or []]
        self.assertIn("Airport status update", operational_titles)
        self.assertIn("NOTAM issued for the flight region", operational_titles)
        self.assertNotIn("Armed attack on a checkpoint", operational_titles)
        by_title = {item["title"]: item.get("section") for item in sanitized.get("operational") or []}
        self.assertEqual(by_title.get("Weather warning for heavy rain"), "weather")
        self.assertEqual(portal_ops.weather_condition({"title": "Extreme heat warning for inland districts"}), "heat")
        self.assertEqual(portal_ops.weather_condition({"title": "Cold snap forecast overnight"}), "cold")
        self.assertEqual(portal_ops.weather_condition({"title": "Weather warning for heavy rain"}), "rain")
        self.assertEqual(portal_ops.weather_condition({"title": "Fog reducing visibility on the coastal road"}), "fog")
        self.assertEqual(by_title.get("Earthquake struck the northern hills"), "disasters")
        self.assertEqual(by_title.get("Flooding after the river burst its banks"), "disasters")
        self.assertEqual(portal_ops.operational_category({"title": "Hurricane warning for the coast"}), "weather")
        self.assertEqual(portal_ops.operational_category({"title": "Hurricane struck the eastern coast"}), "disasters")
        self.assertEqual(portal_ops.operational_category({"title": "Wildfire near the forest road"}), "disasters")
        self.assertEqual(portal_ops.operational_category({"title": "Landslide blocked the mountain pass"}), "disasters")
        self.assertEqual(portal_ops.operational_category({"title": "Volcanic activity increased overnight"}), "disasters")
        self.assertEqual(
            portal_ops.classify_live_event({"country": "Australia", "title": "Rallies planned after strikes on Havana", "location_name": "Melbourne"}),
            ["cuba"],
        )
        self.assertEqual(
            portal_ops.classify_live_event({"country": "Syria", "title": "SANA: talks reported in Havana", "location_name": "Damascus"}),
            ["cuba"],
        )
        self.assertNotIn(
            "mali",
            portal_ops.classify_live_event({"country": "Mali", "title": "Clash reported in Mogadishu", "location_name": "Mogadishu"}),
        )
        dez_places = portal_ops.classify_live_event({"title": "Incident reported in Al-Mayadin", "location_name": "Al-Mayadin"})
        self.assertIn("dez", dez_places)
        iraq_places = portal_ops.classify_live_event({"title": "Blast reported in Erbil", "location_name": "Erbil"})
        self.assertIn("iraq", iraq_places)
        airport_block = {"title": "Roads blocked to the airport and flights cancelled", "category": "Security", "country": "Lebanon"}
        self.assertFalse(portal_ops.is_security_live_event(airport_block))
        self.assertEqual(portal_ops.operational_category(airport_block), "aviation")
        factory = {"title": "Factory blast caused by a chemical fire", "category": "Security", "country": "Lebanon"}
        self.assertFalse(portal_ops.is_security_live_event(factory))
        self.assertEqual(portal_ops.operational_category(factory), "utilities")
        strike = {"title": "Air strike after residents were told to evacuate", "category": "Security", "country": "Lebanon"}
        self.assertTrue(portal_ops.is_security_live_event(strike))
        self.assertNotEqual(portal_ops.operational_category(strike), "travel")
        self.assertIn("cuba", portal_ops.classify_live_event({"country": "Cuba", "title": "Strike reported in Havana", "location_name": "Havana"}))
        lebanon_areas = portal_ops.classify_live_event({"country": "Lebanon", "title": "Strike reported near the town", "location_name": "Example Town"})
        self.assertIn("lebanon", lebanon_areas)
        self.assertIn("me", lebanon_areas)
        self.assertIn("uganda", portal_ops.classify_live_event({"country": "Uganda", "title": "Clash reported in Kampala", "location_name": "Kampala"}))
        self.assertIn("uganda", portal_ops.classify_live_event({"title": "Security incident near Entebbe", "location_name": "Entebbe"}))

    def test_operational_tickers_are_sanitized_and_reject_unsafe_urls(self):
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "syria": {
                            "tickers": {
                                "aviation": {
                                    "status": "Updated",
                                    "items": [
                                        {
                                            "title": "Example airport notice",
                                            "summary": "Example summary for the aviation ticker.",
                                            "source_name": "Example desk",
                                            "source_url": "https://example.test/airport",
                                            "timestamp": "2026-12-28T08:00:00Z",
                                        },
                                        {
                                            "title": "Unsafe link example",
                                            "summary": "This item should keep its text and drop the link.",
                                            "source_name": "Example desk",
                                            "source_url": "javascript:alert(1)",
                                        },
                                    ],
                                },
                                "weather": {
                                    "status": "Updated",
                                    "items": [
                                        {
                                            "title": "Example rain forecast",
                                            "summary": "A fictional forecast of heavy rain.",
                                            "source_name": "Example weather desk",
                                            "source_url": "https://example.test/forecast",
                                            "condition": "rain",
                                        }
                                    ],
                                },
                                "disasters": {
                                    "status": "Updated",
                                    "items": [
                                        {
                                            "title": "Example earthquake report",
                                            "summary": "A fictional earthquake report kept off the live map.",
                                            "source_name": "Example hazard desk",
                                            "source_url": "http://example.test/quake",
                                        }
                                    ],
                                }
                            }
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
        tickers = payload["area_data"]["syria"]["tickers"]
        self.assertEqual(tickers["weather"]["label"], "Weather")
        self.assertEqual(tickers["disasters"]["label"], "Natural Disasters")
        aviation = tickers["aviation"]
        urls = [item["source_url"] for item in aviation["items"]]
        self.assertIn("https://example.test/airport", urls)
        self.assertIn("", urls)
        self.assertEqual(tickers["weather"]["items"][0]["source_url"], "https://example.test/forecast")
        conditions = {row["key"]: row for row in tickers["weather"]["conditions"]}
        self.assertEqual(conditions["rain"]["status"], "Reported")
        self.assertTrue(conditions["rain"]["sourced"])
        self.assertEqual(conditions["heat"]["status"], "No sourced report")
        self.assertEqual(conditions["cold"]["status"], "No sourced report")
        self.assertEqual(conditions["fog"]["status"], "No sourced report")
        self.assertFalse(conditions["heat"]["sourced"])
        self.assertEqual(tickers["disasters"]["items"][0]["source_url"], "http://example.test/quake")
        self.assertEqual(portal_ops_room.safe_http_url("javascript:alert(1)"), "")
        self.assertEqual(portal_ops_room.safe_http_url("https://example.test/ok"), "https://example.test/ok")
        page = self.client.get("/operations")
        html = page.get_data(as_text=True)
        self.assertIn("operational-feeds", html)
        self.assertIn("headline-ticker", html)
        css = self.client.get("/static/portal/operations.css").get_data(as_text=True)
        self.assertIn("ticker-scroll", css)
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn("#FF3B30", css)
        self.assertIn("#FFC000", css)
        self.assertIn("#10B981", css)
        js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        self.assertIn("renderHeadlineTicker", js)
        self.assertIn("ticker-pill", js)
        self.assertIn("is-paused", js)
        self.assertIn("touchstart", js)
        self.assertIn("Live", js)
        self.assertIn("Desk", js)
        self.assertIn("collectLiveFeedTickerItems", js)
        self.assertIn("collectHeadlineBandItems", js)
        self.assertNotIn("collectVerifiedBriefHeadlines", js)
        self.assertNotIn("interleaveTickerRows", js)
        ticker_fn = js[js.find("function renderHeadlineTicker"):js.find("function renderHeadlines")]
        self.assertNotIn("is-brief", ticker_fn)
        self.assertNotIn("No new live items", ticker_fn)
        self.assertIn("AbortController", js)
        self.assertIn("requestSeq", js)
        self.assertIn("noopener noreferrer", js)
        self.assertIn("mouseenter", js)
        self.assertIn("live-feed", css)
        self.assertNotIn("ticker-badge.brief", css)
        self.assertIn("#000000", css)
        self.assertIn("#FF0000", css)
        self.assertIn("#FFC000", css)
        self.assertIn("#00B050", css)
        payload = self.client.get("/portal/api/operations").get_json()
        self.assertIsInstance(payload.get("live"), dict)
        self.assertIsInstance((payload.get("live") or {}).get("events"), list)

    def test_lebanon_is_a_full_operations_area(self):
        uploaded = self._upload(title="Example Lebanon daily", region="Lebanon", doc_type="daily", filename="lebanon.pdf")
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "lebanon": {
                            "rating": "HIGH",
                            "rating_note": "Example Lebanon picture.",
                            "pins": [
                                {
                                    "id": "lb-1",
                                    "lat": 33.89,
                                    "lng": 35.50,
                                    "label": "Example capital incident",
                                    "detail": "Fictional unrest report.",
                                    "kind": "Unrest",
                                    "rating": "HIGH",
                                }
                            ],
                            "tickers": {
                                "aviation": {
                                    "status": "Updated",
                                    "items": [
                                        {
                                            "title": "Example airport road access note",
                                            "summary": "A fictional airport access update.",
                                            "source_name": "Example aviation desk",
                                            "source_url": "https://example.test/lebanon-airport",
                                        }
                                    ],
                                }
                            },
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
        self.assertIn({"id": "lebanon", "name": "Lebanon"}, payload["areas"])
        lebanon = payload["area_data"]["lebanon"]
        self.assertEqual(lebanon["rating"], "HIGH")
        self.assertEqual(lebanon["pins"][0]["id"], "lb-1")
        self.assertEqual(lebanon["tickers"]["aviation"]["items"][0]["source_url"], "https://example.test/lebanon-airport")
        self.assertEqual(lebanon["tickers"]["weather"]["label"], "Weather")
        self.assertEqual(lebanon["tickers"]["disasters"]["label"], "Natural Disasters")
        slots = [item for item in payload["country_slots"] if item["country"] == "Lebanon"]
        self.assertTrue(slots)
        page = self.client.get("/operations").get_data(as_text=True)
        self.assertIn('data-area="lebanon"', page)
        self.assertIn('value="lebanon"', page)

    def test_uganda_is_a_full_operations_area(self):
        self._login("dawn@example.test", "admin-test-password")
        empty = self.client.get("/portal/api/operations").get_json()
        self.assertIn({"id": "uganda", "name": "Uganda"}, empty["areas"])
        self.assertEqual(empty["area_data"]["uganda"]["rating"], "MEDIUM")
        self.assertEqual(empty["area_data"]["uganda"]["tickers"]["aviation"]["label"], "Aviation & Airspace")
        self.assertEqual(empty["area_data"]["uganda"]["tickers"]["travel"]["label"], "Travel Advisories")
        self.assertEqual(empty["area_data"]["uganda"]["tickers"]["protests"]["label"], "Protests & Civil Unrest")
        self.assertEqual(empty["area_data"]["uganda"]["tickers"]["weather"]["label"], "Weather")
        self.assertEqual(empty["area_data"]["uganda"]["tickers"]["utilities"]["label"], "Utilities & Infrastructure")
        self.assertEqual(empty["area_data"]["uganda"]["tickers"]["borders"]["label"], "Land Border Crossings")
        self.assertEqual(empty["area_data"]["uganda"]["tickers"]["maritime"]["label"], "Maritime")
        self.assertEqual(empty["area_data"]["uganda"]["tickers"]["disasters"]["label"], "Natural Disasters")
        self.assertEqual(empty["area_data"]["uganda"]["tickers"]["health"]["label"], "Health & Medical")
        slots = [item for item in empty["country_slots"] if item["country"] == "Uganda"]
        self.assertEqual({item["doc_type"] for item in slots}, {"daily", "weekly", "monthly", "risk assessment", "situation report"})

        uploaded = self._upload(
            title="Example Uganda Country Threat and Risk Assessment",
            region="Uganda",
            doc_type="risk assessment",
            filename="uganda-risk-assessment.pdf",
        )
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        daily = self._upload(title="Example Uganda daily", region="UG", doc_type="daily", filename="uganda-daily.pdf")
        self.assertEqual(daily.status_code, 201, daily.get_data(as_text=True))
        published = self.client.post(
            "/api/v1/reports",
            data={
                "tenant": "emerald",
                "region": "Uganda",
                "tier": "Risk Assessment",
                "report_date": "2026-12-28",
                "title": "Example Uganda risk assessment report",
                "headlines": json.dumps(["A", "B", "C"]),
                "status": "draft",
                "notify_subscribers": "false",
                "pdf": (io.BytesIO(MINIMAL_PDF), "uganda-ra.pdf"),
            },
            headers=API_HEADERS,
        )
        self.assertEqual(published.status_code, 201, published.get_data(as_text=True))
        self.assertEqual(published.get_json()["report"]["region"], "Uganda")

        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "uganda": {
                            "rating": "HIGH",
                            "rating_note": "Example Uganda picture.",
                            "pins": [
                                {
                                    "id": "ug-1",
                                    "lat": 0.3476,
                                    "lng": 32.5825,
                                    "label": "Example capital incident",
                                    "detail": "Fictional unrest report.",
                                    "kind": "Unrest",
                                    "rating": "HIGH",
                                }
                            ],
                            "tickers": {
                                "aviation": {
                                    "status": "Updated",
                                    "items": [
                                        {
                                            "title": "Example Entebbe airport access note",
                                            "summary": "A fictional airport access update.",
                                            "source_name": "Example aviation desk",
                                            "source_url": "https://example.test/uganda-airport",
                                        }
                                    ],
                                }
                            },
                        }
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        payload = self.client.get("/portal/api/operations").get_json()
        uganda = payload["area_data"]["uganda"]
        self.assertEqual(uganda["rating"], "HIGH")
        self.assertEqual(uganda["pins"][0]["id"], "ug-1")
        self.assertEqual(uganda["tickers"]["aviation"]["items"][0]["source_url"], "https://example.test/uganda-airport")
        issued = [item for item in payload["country_slots"] if item["country"] == "Uganda" and item["doc_type"] == "risk assessment"]
        self.assertTrue(issued)
        self.assertEqual(issued[0]["status"], "Issued")
        listing = self.client.get("/portal/api/operations/library?region=Uganda&type=risk assessment").get_json()
        titles = [item["title"] for item in listing.get("documents") or []]
        self.assertIn("Example Uganda Country Threat and Risk Assessment", titles)
        page = self.client.get("/operations").get_data(as_text=True)
        self.assertIn('data-area="uganda"', page)
        self.assertIn("country-chip", page)
        self.assertIn("🇺🇬", page)
        self.assertIn('value="uganda"', page)
        js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        self.assertIn("uganda: [[-1.50, 29.50], [4.30, 35.10]]", js)
        self.assertIn("#FFC000", self.client.get("/static/portal/operations.css").get_data(as_text=True))
        self.assertTrue(portal_ops._uganda_coordinates_ok((0.3476, 32.5825)))
        self.assertTrue(portal_ops._uganda_coordinates_ok((0.0512, 32.4637)))
        self.assertFalse(portal_ops._uganda_coordinates_ok((33.89, 35.50)))

    def test_kenya_is_a_full_operations_area(self):
        self._login("dawn@example.test", "admin-test-password")
        empty = self.client.get("/portal/api/operations").get_json()
        self.assertIn({"id": "kenya", "name": "Kenya"}, empty["areas"])
        self.assertEqual(empty["area_data"]["kenya"]["rating"], "HIGH")
        self.assertEqual(empty["area_data"]["uganda"]["rating"], "MEDIUM")
        self.assertEqual([item["id"] for item in empty["areas"]], ["syria", "dez", "me", "iraq", "sudan", "mali", "saudi", "cuba", "lebanon", "uganda", "kenya", "hormuz"])
        slots = [item for item in empty["country_slots"] if item["country"] == "Kenya"]
        self.assertEqual({item["doc_type"] for item in slots}, {"daily", "weekly", "monthly", "risk assessment", "situation report"})
        self.assertTrue(all(item["status"] != "Issued" for item in slots))
        page = self.client.get("/operations").get_data(as_text=True)
        self.assertIn('data-area="kenya"', page)
        self.assertIn("🇰🇪", page)
        self.assertIn('value="kenya"', page)
        self.assertIn('data-country-report="daily"', page)
        self.assertIn('data-country-report="weekly"', page)
        self.assertIn('data-country-report="monthly"', page)
        self.assertIn("Country Threat and Risk Assessment", page)
        js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        admin_js = self.client.get("/static/portal/ops.js").get_data(as_text=True)
        self.assertIn("kenya: [[-4.8, 33.8], [5.6, 41.95]]", js)
        self.assertIn('kenya: "ke"', js)
        self.assertIn("kenya: [[-4.8, 33.8], [5.6, 41.95]]", admin_js)
        self.assertNotIn("setView(AREA_CENTRES.kenya", js)
        self.assertNotIn("setView(AREA_CENTRES.kenya", admin_js)
        self.assertIn("AREA_BOUNDS[state.area]", admin_js)
        css = self.client.get("/static/portal/ivory.css").get_data(as_text=True)
        self.assertIn('.ops-shell[data-country="kenya"] #ops-map', css)
        self.assertIn('shell.setAttribute("data-country", state.area)', admin_js)
        self.assertIn("uganda: [[-1.50, 29.50], [4.30, 35.10]]", js)
        flag = self.client.get("/static/portal/flags/ke.webp")
        self.assertEqual(flag.status_code, 200)
        self.assertEqual(self.client.get("/static/portal/flags/ke-sm.webp").status_code, 200)
        self.assertEqual(self.client.get("/static/portal/flags/ke.svg").status_code, 200)
        self.assertIn("kenya", portal_ops.classify_live_event({"title": "Security incident in Nairobi", "location_name": "Nairobi"}))
        self.assertIn("kenya", portal_ops.classify_live_event({"title": "Clash reported in Mandera, Kenya", "location_name": "Mandera"}))
        self.assertIn("kenya", portal_ops.classify_live_event({"country": "Kenya", "title": "Incident reported", "location_name": "Kenya"}))
        self.assertNotIn("kenya", portal_ops.classify_live_event({"title": "Clash reported in Kampala", "location_name": "Kampala", "country": "Uganda"}))
        self.assertNotIn("kenya", portal_ops.classify_live_event({"title": "Blast reported in Mogadishu", "location_name": "Mogadishu", "country": "Somalia"}))
        self.assertNotIn("kenya", portal_ops.classify_live_event({"title": "Incident reported in Addis Ababa", "location_name": "Addis Ababa", "country": "Ethiopia"}))
        self.assertNotIn("kenya", portal_ops.classify_live_event({"title": "Clash reported in Moyale, Ethiopia", "location_name": "Moyale"}))
        self.assertNotIn("kenya", portal_ops.classify_live_event({"title": "KDF statement on banditry", "location_name": ""}))
        self.assertIn("uganda", portal_ops.classify_live_event({"title": "Security incident near Entebbe", "location_name": "Entebbe"}))
        self.assertTrue(portal_ops._kenya_coordinates_ok((-1.2921, 36.8219)))
        self.assertTrue(portal_ops._kenya_coordinates_ok((-4.0435, 39.6682)))
        self.assertFalse(portal_ops._kenya_coordinates_ok((2.0469, 45.3182)))
        self.assertFalse(portal_ops._kenya_coordinates_ok((0.3476, 32.5825)))
        self.assertFalse(portal_ops._kenya_coordinates_ok((9.032, 38.7469)))
        self.assertEqual(portal_ops.kenya_live_precision({"title": "Clash in Nairobi", "location_name": "Nairobi", "geo_precision": "City / Area"}), "Town-level")
        self.assertEqual(portal_ops.kenya_live_precision({"title": "Incident in the North Rift", "location_name": "North Rift", "geo_precision": "Country"}), "Area-level")
        self.assertEqual(portal_ops.location_precision_label("Exact Site"), "Exact")
        airport = {"title": "Nairobi airport flights delayed", "category": "Security", "country": "Kenya", "location_name": "Nairobi"}
        self.assertFalse(portal_ops.is_security_live_event(airport))
        self.assertEqual(portal_ops.operational_category(airport), "aviation")
        clash = {"title": "Armed clash reported in Garissa", "category": "Security", "country": "Kenya", "location_name": "Garissa"}
        self.assertTrue(portal_ops.is_security_live_event(clash))

    def test_feature_stories_are_not_live_security_incidents(self):
        feature = {
            "title": "The Nairobi roundabout home to 50 churches",
            "summary": "The roundabout lies on one on Nairobi's busiest roads, but the churches now face an uncertain future.",
            "category": "Security",
            "feed_category": "Security",
            "country": "Kenya",
            "location_name": "Nairobi",
        }
        self.assertFalse(portal_ops.is_security_live_event({"title": feature["title"]}))
        self.assertFalse(portal_ops.is_security_live_event(feature))
        self.assertEqual(serve_map.classify_threat(feature["title"] + " " + feature["summary"]), (None, ""))
        similar = [
            {"title": "A quiet Sunday market in Kampala", "summary": "Traders sold fruit beside the cathedral.", "feed_category": "Security", "country": "Uganda"},
            {"title": "Kenyan runners prepare for the city marathon", "summary": "The race starts beside the park.", "category": "Security", "country": "Kenya"},
            {"title": "Damascus museum reopens its textile gallery", "summary": "The exhibition includes old silk.", "feed_category": "Conflict", "country": "Syria"},
            {"title": "Khartoum cafe serves a new breakfast menu", "summary": "The owner opened a second room.", "category": "Security", "country": "Sudan"},
            {"title": "Baghdad book fair draws weekend visitors", "summary": "Publishers brought new novels.", "feed_category": "Security", "country": "Iraq"},
            {"title": "Nairobi fashion week opens downtown", "summary": "Designers showed summer cloth.", "category": "Security", "country": "Kenya"},
        ]
        for item in similar:
            self.assertFalse(portal_ops.is_security_live_event(item), item["title"])
        kept = [
            {"title": "Attack on a church in Nairobi", "summary": "Worshippers were leaving the service.", "feed_category": "Security", "country": "Kenya"},
            {"title": "Shooting reported in Mombasa", "country": "Kenya"},
            {"title": "Bombing in Damascus", "country": "Syria"},
            {"title": "Kidnap reported in Khartoum", "country": "Sudan"},
            {"title": "Armed clash in Baghdad", "country": "Iraq"},
            {"title": "Violent protest in Nairobi", "country": "Kenya"},
            {"title": "Gunmen attack a village", "summary": "The attack happened before dawn.", "country": "Syria"},
            {"title": "Security update", "summary": "A bombing was reported in Khartoum.", "feed_category": "Security", "country": "Sudan"},
        ]
        for item in kept:
            self.assertTrue(portal_ops.is_security_live_event(item), item["title"])
        features = []
        for index, item in enumerate([feature] + similar + kept):
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [36.8219, -1.2921]},
                "properties": {
                    **item,
                    "timestamp": "2026-12-29T07:34:00Z",
                    "source_url": "https://example.test/feature-%s" % index,
                },
            })
        with patch("portal_ops._live_features_from_payload", return_value=features), patch(
            "serve_map.data_response", return_value={"features": features}
        ):
            live = portal_ops.live_reported_events(limit=40)
        titles = [item["title"] for item in live["events"]]
        self.assertNotIn(feature["title"], titles)
        for item in similar:
            self.assertNotIn(item["title"], titles)
        for item in kept:
            self.assertIn(item["title"], titles)
        sanitized = portal_ops_room._sanitize_live({"ok": True, "events": [feature] + kept})
        sanitized_titles = [item["title"] for item in sanitized["events"]]
        self.assertNotIn(feature["title"], sanitized_titles)
        self.assertIn("Attack on a church in Nairobi", sanitized_titles)

    def test_incident_vocabulary_keeps_real_reports_and_drops_feature_matches(self):
        must_pass = [
            "IED blast on road near Mandera wounds four police",
            "RSF shells El Fasher market",
            "Artillery fire reported in Daraa countryside",
            "Rocket lands near Erbil airport",
            "Two bodies found with gunshot wounds in Deir ez-Zor",
            "Bandits kill three herders in Baringo",
            "Assassination of local commander in Daraa",
            "قصف مدفعي على ريف درعا",
            "Suicide bomber targets Mogadishu checkpoint",
            "Coast guard seizes weapons shipment",
            "Mortar rounds hit a village outside Homs",
            "Missile strike reported near Kirkuk",
            "Landmine wounds two farmers in Gedaref",
            "Gunfire heard after an ambush near Bentiu",
            "Drone attack on a base outside Erbil",
            "Armed incursion reported near Quneitra",
            "Journalist detained at a checkpoint in Khartoum",
            "Looting after clashes in Omdurman",
            "Piracy warning after a vessel is hijacked off Somalia",
            "Shelling hits a market in El Fasher",
            "Gunmen wound a driver in Mandera",
            "Explosion injures three in Mogadishu",
            "Troops ambushed on the road to Wajir",
            "Airstrike reported in Idlib countryside",
            "Clash kills two in Deir ez-Zor",
            "Bomb detonates near a police post in Garissa",
            "Roadside mine blast in Turkana",
            "Kidnappers seize a trader in Kaduna",
            "Protest turns violent in Khartoum",
            "Arrest after a raid in Damascus",
            "Attack on a church in Aleppo",
            "Shooting wounds a guard in Basra",
            "Artillery shells fall near Daraa",
            "Rocket fire reported in Erbil",
            "IED blast reported in Mogadishu",
            "Casualties reported after clashes in Nyala",
            "Hostage taken in a raid near Baidoa",
            "Armed men kill a herder in Samburu",
            "Suicide bombing at a checkpoint in Kismayo",
            "Navy intercepts a weapons shipment",
        ]
        must_fail = [
            "Kenya's coffee price explosion",
            "Film about kidnapping wins award in Nairobi",
            "Tea exports hit by strike at Mombasa port",
            "Heart attack deaths rise in Kenya",
            "The Nairobi roundabout home to 50 churches",
        ]
        for title in must_pass:
            self.assertTrue(
                portal_ops.is_security_live_event({"title": title, "feed_category": "Security", "country": "Kenya"}),
                title,
            )
        for title in must_fail:
            self.assertFalse(
                portal_ops.is_security_live_event({"title": title, "feed_category": "Security", "country": "Kenya"}),
                title,
            )
        self.assertGreaterEqual(len(must_pass), 40)

    def test_general_news_needs_location_and_incident_evidence(self):
        rejected = [
            "Kenya opens new tea factory in Kericho",
            "The best beaches in Mombasa for 2027",
            "Why Nairobi's coffee shops are booming",
            "Sudan's football team qualifies for cup",
            "Syria's central bank launches new banknotes",
            "Kenya's president meets investors in London",
            "Kenyan runner shoots to fame at Boston marathon",
            "Bank under fire over fees in Nairobi",
        ]
        accepted = [
            "Grenade attack wounds two in Mogadishu",
            "Hostages freed after raid in Bamako",
            "Fighters advance on Khartoum airport",
            "Settlers torch a village near Nablus",
            "Drones target a base outside Erbil",
            "Sniper fire reported in Aleppo",
            "Prison break in Damascus leaves guards dead",
            "Stabbing at Beirut cafe leaves one dead",
            "Tanks enter a town outside Homs",
            "Tribal fighting kills four in Darfur",
        ]
        for title in rejected:
            self.assertFalse(
                portal_ops.is_security_live_event({
                    "title": title,
                    "feed_category": "Security",
                    "source_name": "BBC News Africa",
                    "country": "Kenya",
                    "location_name": "Nairobi",
                }),
                title,
            )
        for title in accepted:
            self.assertTrue(
                portal_ops.is_security_live_event({
                    "title": title,
                    "feed_category": "Security",
                    "source_name": "BBC News Africa",
                    "country": "Syria",
                    "location_name": "Damascus",
                }),
                title,
            )
        self.assertFalse(portal_ops.is_security_live_event({
            "title": "Clash reported overnight",
            "feed_category": "Security",
            "source_name": "BBC News Africa",
        }))
        self.assertTrue(portal_ops.is_security_live_event({
            "title": "Police say three wounded in overnight raid",
            "feed_category": "Security",
            "source_name": "BBC News Africa",
            "location_name": "Nairobi",
            "country": "Kenya",
        }))
        self.assertFalse(portal_ops.is_security_live_event({
            "title": "Defense Ministry vows to strengthen national power in Tehran",
            "feed_category": "Security",
            "source_name": "BBC World Security",
            "location_name": "Tehran",
            "country": "Iran",
        }))
        self.assertTrue(portal_ops.is_security_live_event({
            "title": "Security update from the capital",
            "feed_category": "Security",
            "source_name": "UK FCDO Travel Advice",
            "location_name": "Damascus",
            "country": "Syria",
        }))
        self.assertTrue(portal_ops.is_dedicated_security_source({"source_name": "GDELT Security Incidents"}))
        self.assertTrue(portal_ops.is_general_news_source({"source_name": "BBC News Africa"}))
        self.assertTrue(portal_ops.is_general_news_source({"source_name": ""}))
        import feed_quality
        town = feed_quality.geolocate(title="Clash in Mombasa", country="Kenya")
        self.assertEqual(town["area"], "Mombasa")
        self.assertEqual(town["geo_precision"], "City / Area")
        broad = feed_quality.geolocate(title="Security update for Kenya", country="Kenya")
        self.assertEqual(broad["geo_precision"], "Country")
        border = feed_quality.geolocate(title="Clash reported in Moyale, Ethiopia", country="Ethiopia")
        self.assertNotEqual(border.get("country"), "Kenya")

    def test_strait_of_hormuz_tab_and_live_map_endpoint(self):
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "hormuz": {
                            "rating": "HIGH",
                            "pins": [
                                {
                                    "id": "hz-1",
                                    "lat": 26.55,
                                    "lng": 56.25,
                                    "label": "Example tanker security incident",
                                    "detail": "Fictional maritime security report for the strait.",
                                    "place": "Strait of Hormuz",
                                    "kind": "Security",
                                    "rating": "HIGH",
                                    "timestamp": "2026-12-20T08:00:00Z",
                                    "source_url": "https://example.test/hormuz",
                                    "source_name": "Example maritime desk",
                                }
                            ],
                        }
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        html = self.client.get("/operations").get_data(as_text=True)
        self.assertIn('data-view="hormuz"', html)
        self.assertIn("Strait of Hormuz", html)
        self.assertIn("room-map-hormuz", html)
        js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        self.assertIn("renderHormuzMap", js)
        self.assertIn("/portal/api/operations/hormuz", js)
        self.assertIn("26.55", js)
        payload = self.client.get("/portal/api/operations").get_json()
        self.assertIn({"id": "hormuz", "name": "Strait of Hormuz"}, payload["areas"])
        hormuz = self.client.get("/portal/api/operations/hormuz")
        self.assertEqual(hormuz.status_code, 200)
        body = hormuz.get_json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["area"], "hormuz")
        self.assertEqual(body["center"], [26.55, 56.25])
        self.assertEqual(body["zoom"], 8)
        self.assertEqual(body["window_days"], 90)
        titles = [item["title"] for item in body["incidents"]]
        self.assertIn("Example tanker security incident", titles)
        incident = next(item for item in body["incidents"] if item["id"] == "hz-1")
        self.assertEqual(incident["location"], "Strait of Hormuz")
        self.assertEqual(incident["severity"], "HIGH")
        self.assertEqual(incident["source_url"], "https://example.test/hormuz")
        self.assertEqual(self.client.get("/operations/api/hormuz").status_code, 200)
        self.assertIn("hormuz", portal_ops.classify_live_event({
            "country": "Oman",
            "title": "Security incident reported in the Strait of Hormuz",
            "location_name": "Strait of Hormuz",
        }))

    def test_country_forecast_schema_renders_only_filed_days(self):
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "syria": {
                            "rating": "HIGH",
                            "places": [
                                {
                                    "name": "Example Governorate",
                                    "rating": "HIGH",
                                    "trend": "Up",
                                    "trend_tone": "rising",
                                    "detail": "Fictional governorate note.",
                                    "count": 3,
                                    "spark": [1, 2, 3],
                                }
                            ],
                            "threats": [
                                {
                                    "name": "Example threat",
                                    "score": 12,
                                    "level": "HIGH",
                                    "detail": "HIGH · STEADY · LIKELIHOOD 3 × IMPACT 4",
                                }
                            ],
                            "pulse": [
                                {
                                    "time": "09:27",
                                    "place": "Example Town",
                                    "kind": "PROTEST",
                                    "detail": "Fictional pulse item.",
                                    "pin": "17",
                                }
                            ],
                            "forecast": {
                                "title": "The week on a page",
                                "period": "28 December 2026 to 3 January 2027",
                                "timezone_label": "Damascus local time",
                                "bottom_line": "Fictional bottom line for the filed forecast.",
                                "days": [
                                    {
                                        "date": "2026-12-28",
                                        "label": "Mon 28 Dec",
                                        "level": "CAUTION",
                                        "items": [{"text": "Fog on the coast", "symbol": "fog"}],
                                        "areas": "North and centre",
                                        "advice": "Leave after the fog lifts",
                                    }
                                ],
                            },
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
        syria = payload["area_data"]["syria"]
        self.assertEqual(syria["places"][0]["spark"], [1.0, 2.0, 3.0])
        self.assertEqual(syria["pulse"][0]["pin"], "17")
        self.assertEqual(syria["forecast"]["days"][0]["items"][0]["symbol"], "fog")
        self.assertEqual(payload["area_data"]["iraq"].get("forecast") or {}, {})
        html = self.client.get("/operations").get_data(as_text=True)
        self.assertIn("Governorate vitals", html)
        self.assertIn("day-forecast", html)
        js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        self.assertIn("The week on a page", js)
        self.assertIn("forecast-svg", js)

    def test_viewer_cannot_create_another_viewer(self):
        created = self._create_viewer().get_json()
        self._set_password(created["set_password_url"])
        self._login("boss@example.test", "viewer-test-password")
        denied = self.client.post(
            "/api/v1/viewers",
            data=json.dumps({"email": "other@example.test"}),
            content_type="application/json",
        )
        self.assertEqual(denied.status_code, 403)


    def test_empty_admin_panels_and_status_chips(self):
        ops = self.client.get("/static/portal/ops.js").get_data(as_text=True)
        room = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        pins = self.client.get("/static/portal/map-pins.js").get_data(as_text=True)
        self.assertIn("No headlines filed for this country", ops)
        self.assertIn("No tripwires filed for this country", ops)
        self.assertIn("No airport entries filed for this country", ops)
        self.assertNotIn("headlineBlock.hidden = !headlines.length", ops)
        self.assertIn('button.classList.add("hidden")', room)
        self.assertIn("Daily brief not yet issued", room)
        self.assertIn("Type not filed", pins)
        self.assertIn("#94A3B8", pins)
        script = """
const fs = require('fs');
const vm = require('vm');
const ctx = { window: {}, console };
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('static/portal/map-pins.js', 'utf8'), ctx);
const pins = ctx.window.EmeraldMapPins;
const rated = pins.legendHtml([{ kind: 'Armed attack', rating: 'HIGH' }, { kind: 'Strike', rating: 'LOW' }]);
if (rated.includes('Incident type')) throw new Error('rated map kept the type row');
if (!rated.includes('HIGH') || !rated.includes('LOW')) throw new Error('rated map missed ratings');
const mixed = pins.legendHtml([
  { kind: 'Armed attack', rating: 'HIGH' },
  { kind: 'Checkpoint search', rating: '' },
  { kind: '', rating: '' },
]);
if (!mixed.includes('Incident type') || !mixed.includes('Checkpoint search') || !mixed.includes('Type not filed')) throw new Error('mixed key missed unrated types');
if (mixed.includes('Armed attack')) throw new Error('mixed key listed a rated type');
if (!mixed.includes('HIGH')) throw new Error('mixed key missed the drawn rating');
pins.prepare([{ kind: 'Checkpoint search' }, { kind: 'Road closure' }]);
if (pins.toneFor('Checkpoint search') === pins.toneFor('Road closure')) throw new Error('two types share a colour');
const blank = pins.legendHtml([]);
if (blank.includes('Incident type')) throw new Error('empty key showed a type heading');
"""
        checked = __import__("subprocess").run(["node", "-e", script], cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True)
        self.assertEqual(checked.returncode, 0, checked.stderr or checked.stdout)


    def test_starlink_entries_survive_merge_and_snapshot(self):
        entry = {
            "place": "Example federal",
            "status": "Not confirmed",
            "bring_in": "Example: bringing a terminal in is not confirmed.",
            "use": "Example: use is not confirmed.",
            "sea_and_vehicles": "Example: sea and vehicle use is not confirmed.",
            "penalties": "Example: penalties are not confirmed.",
            "practical_risk": "Example: practical risk is not confirmed.",
            "what_to_do": "Example: check with the regulator before travel.",
            "summary": "Example summary for the test.",
            "confidence": "Low",
            "checked_on": "2026-12-29",
            "sources_last_updated": "2026-12-23",
            "last_checked": "2026-12-29",
            "sources": [
                {
                    "title": "Example regulator note",
                    "url": "https://example.test/starlink-example",
                    "says": "Example source text for the test.",
                    "last_updated": "2026-12-23",
                },
                {
                    "title": "Example undated note",
                    "url": "https://example.test/starlink-undated",
                    "says": "Example source with no date.",
                },
            ],
        }
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps({"mode": "merge", "areas": {"iraq": {"starlink": [entry, dict(entry, place="Example Kurdistan Region", status="Permit only")]}}}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        kept = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps({"mode": "merge", "areas": {"iraq": {"rating_note": "Example rating note only."}}}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(kept.status_code, 200, kept.get_data(as_text=True))
        snapshot = self.client.post(
            "/api/v1/ops-snapshot",
            data=json.dumps({"mode": "merge", "areas": {"iraq": {"rating": "HIGH", "rating_note": "Example snapshot note."}}}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(snapshot.status_code, 200, snapshot.get_data(as_text=True))
        self._login("dawn@example.test", "admin-test-password")
        payload = self.client.get("/portal/api/operations").get_json()
        iraq = payload["area_data"]["iraq"]["starlink"]
        self.assertEqual(len(iraq), 2)
        self.assertEqual(iraq[0]["status"], "Not confirmed")
        self.assertEqual(iraq[1]["place"], "Example Kurdistan Region")
        self.assertEqual(iraq[0]["summary"], "Example summary for the test.")
        self.assertEqual(iraq[0]["sources_last_updated"], "2026-12-23")
        self.assertEqual(iraq[0]["last_checked"], "2026-12-29")
        self.assertEqual(iraq[0]["sources"][0]["last_updated"], "2026-12-23")
        self.assertEqual(iraq[0]["sources"][1]["last_updated"], "")
        admin = self.client.get("/portal/api/admin/ops?tenant=emerald").get_json()
        self.assertEqual(admin["snapshot"]["areas"]["iraq"]["starlink"][0]["sources"][0]["says"], "Example source text for the test.")
        bad = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps({"mode": "merge", "areas": {"kenya": {"starlink": [{"status": "HIGH"}]}}}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(bad.status_code, 400)
        page = self.client.get("/operations").get_data(as_text=True)
        admin_page = self.client.get("/admin/ops").get_data(as_text=True)
        self.assertIn('id="starlink-btn"', page)
        self.assertIn('id="starlink-btn"', admin_page)
        self.assertIn("/static/portal/brand/starlink-logo.png", page)
        self.assertIn("/static/portal/brand/starlink-logo.png", admin_page)
        self.assertIn(">Rules<", page)
        self.assertIn(">Rules<", admin_page)
        self.assertIn('aria-label="Starlink rules"', page)
        self.assertIn('aria-label="Starlink rules"', admin_page)
        self.assertNotIn("starlink-logo.svg", page)
        self.assertNotIn("starlink-logo.svg", admin_page)
        self.assertNotIn(">Starlink rules<", page)
        logo = self.client.get("/static/portal/brand/starlink-logo.png")
        self.assertEqual(logo.status_code, 200)
        logo_bytes = logo.get_data()
        self.assertEqual(__import__("hashlib").sha1(logo_bytes).hexdigest(), "014548ce6658f0bb8f96026c83433aa9b726b5eb")
        self.assertEqual(logo_bytes[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(int.from_bytes(logo_bytes[16:20], "big"), 612)
        self.assertEqual(int.from_bytes(logo_bytes[20:24], "big"), 101)
        missing = self.client.get("/static/portal/brand/starlink-logo.svg")
        self.assertEqual(missing.status_code, 404)
        script = self.client.get("/static/portal/starlink.js").get_data(as_text=True)
        self.assertIn("Starlink rules not yet checked", script)
        self.assertIn("not legal advice", script)
        self.assertIn("Starlink is a trademark of SpaceX. Emerald is not affiliated with or endorsed by Starlink.", script)
        self.assertIn('aria-label", "Starlink rules"', script)
        self.assertNotIn("Starlink rules for ", script)
        self.assertIn("Deir ez-Zor uses the Syria Starlink entry.", script)
        self.assertIn("Starlink rules - ", script)
        self.assertIn("Can I bring one in?", script)
        self.assertIn("Can I use it?", script)
        self.assertIn("December", script)
        self.assertIn("starlink-close", script)
        self.assertIn("date not shown", script)
        self.assertIn("Sources last updated - ", script)
        self.assertIn("Last checked by Emerald - ", script)
        self.assertNotIn("toISOString", script)

    def test_briefs_section_sits_under_the_country_name(self):
        self._login("dawn@example.test", "admin-test-password")
        operations = self.client.get("/operations").get_data(as_text=True)
        admin = self.client.get("/admin/ops").get_data(as_text=True)
        ops_js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        admin_js = self.client.get("/static/portal/ops.js").get_data(as_text=True)
        self.assertIn("Briefs and assessments", operations)
        self.assertIn("Briefs and assessments", admin)
        self.assertLess(operations.find('id="country-masthead"'), operations.find('id="briefs-section"'))
        self.assertIn("Daily briefs", operations)
        self.assertIn("Weekly briefs", operations)
        self.assertIn("Monthly briefs", operations)
        self.assertIn("Country Threat and Risk Assessment", operations)
        self.assertIn("Daily briefs", admin)
        self.assertIn("Back to country overview", operations)
        self.assertIn("Back to country overview", admin)
        self.assertIn("No daily briefs have been issued yet.", ops_js)
        self.assertIn("No daily briefs have been issued yet.", admin_js)
        self.assertIn("/portal/api/admin/library", admin_js)
        self.assertIn("/admin/library/", admin_js)
        self.assertIn('state.area !== "hormuz"', ops_js)
        self.assertIn('state.area !== "hormuz"', admin_js)
        self.assertIn("briefs-doc-open", ops_js)
        self.assertIn("briefs-doc-open", admin_js)
        self.assertNotIn("Structured weekly risk assessment", ops_js)
        variant = self._upload(title="Example Syria daily brief", region="Syria", doc_type="daily brief", filename="daily-brief.pdf")
        tra = self._upload(title="Example Syria TRA", region="Syria", doc_type="TRA", filename="tra.pdf")
        self.assertEqual(variant.status_code, 201, variant.get_data(as_text=True))
        self.assertEqual(tra.status_code, 201, tra.get_data(as_text=True))
        daily = self.client.get("/portal/api/operations/library?region=Syria&type=daily&page_size=100").get_json()
        risk = self.client.get("/portal/api/operations/library?region=Syria&type=risk%20assessment&page_size=100").get_json()
        self.assertIn("Example Syria daily brief", [item["title"] for item in daily["documents"]])
        self.assertIn("Example Syria TRA", [item["title"] for item in risk["documents"]])
        admin_daily = self.client.get("/portal/api/admin/library?region=Syria&type=daily").get_json()
        admin_risk = self.client.get("/portal/api/admin/library?region=Syria&type=TRA").get_json()
        self.assertIn("Example Syria daily brief", [item["title"] for item in admin_daily["documents"]])
        self.assertIn("Example Syria TRA", [item["title"] for item in admin_risk["documents"]])

    def test_compliance_tab_lists_official_sources(self):
        self._login("dawn@example.test", "admin-test-password")
        operations = self.client.get("/operations").get_data(as_text=True)
        admin = self.client.get("/admin/ops").get_data(as_text=True)
        script = self.client.get("/static/portal/compliance.js").get_data(as_text=True)
        self.assertIn('data-view="compliance"', operations)
        self.assertIn(">Compliance<", operations)
        self.assertIn('id="ops-compliance-btn"', admin)
        self.assertIn('id="ops-compliance-more"', admin)
        self.assertIn("/static/portal/compliance.js", operations)
        self.assertIn("/static/portal/compliance.js", admin)
        self.assertIn("This is general information, not legal advice.", script)
        self.assertIn("Links checked - 30 December 2026", script)
        self.assertIn("https://ico.org.uk/for-organisations/data-protection-fee/data-protection-fee", script)
        self.assertIn("https://www.gov.uk/register-for-vat", script)
        self.assertIn("£90,000", script)
        self.assertIn("https://developer.x.com/en/developer-terms/agreement", script)
        self.assertNotIn("we are compliant", script.lower())
        self.assertNotIn("status tick", script.lower())
        for banned in FORBIDDEN:
            self.assertNotIn(banned, script)

    def test_syria_governorates_and_deir_ez_zor_access(self):
        self._login("dawn@example.test", "admin-test-password")
        tagged = self._upload(
            title="Example Al-Hasakah Daily Brief",
            region="Syria",
            doc_type="daily",
            governorate="Al-Hasakah",
            filename="hasakah.pdf",
        )
        named = self._upload(
            title="Emerald Damascus Daily Brief 25 Dec 2026",
            region="Syria",
            doc_type="daily",
            filename="damascus.pdf",
        )
        national = self._upload(
            title="Example Syria daily brief",
            region="Syria",
            doc_type="daily",
            filename="syria.pdf",
        )
        dez = self._upload(
            title="Example Deir ez-Zor Daily Brief",
            region="Deir ez-Zor",
            doc_type="daily",
            filename="dez.pdf",
        )
        self.assertEqual(tagged.status_code, 201, tagged.get_data(as_text=True))
        self.assertEqual(tagged.get_json()["document"]["governorate"], "al-hasakah")
        self.assertEqual(named.status_code, 201, named.get_data(as_text=True))
        self.assertEqual(national.status_code, 201, national.get_data(as_text=True))
        self.assertEqual(dez.status_code, 201, dez.get_data(as_text=True))
        syria_daily = self.client.get("/portal/api/operations/library?region=Syria&type=daily&page_size=100").get_json()
        syria_titles = [item["title"] for item in syria_daily["documents"]]
        self.assertIn("Example Syria daily brief", syria_titles)
        self.assertNotIn("Example Al-Hasakah Daily Brief", syria_titles)
        self.assertNotIn("Emerald Damascus Daily Brief 25 Dec 2026", syria_titles)
        reports = self.client.get("/portal/api/operations/library?page_size=100").get_json()
        report_titles = [item["title"] for item in reports["documents"]]
        self.assertNotIn("Example Al-Hasakah Daily Brief", report_titles)
        hasakah = self.client.get("/portal/api/operations/library?governorate=Al-Hasakah&type=daily&page_size=100").get_json()
        self.assertEqual([item["title"] for item in hasakah["documents"]], ["Example Al-Hasakah Daily Brief"])
        damascus = self.client.get("/portal/api/admin/library?governorate=Damascus&type=daily").get_json()
        self.assertIn("Emerald Damascus Daily Brief 25 Dec 2026", [item["title"] for item in damascus["documents"]])
        syria_dez_title = self._upload(
            title="Example Syria note on Deir ez-Zor",
            region="Syria",
            doc_type="daily",
            filename="syria-dez-title.pdf",
        )
        self.assertEqual(syria_dez_title.status_code, 201, syria_dez_title.get_data(as_text=True))
        dez_listing = self.client.get("/portal/api/operations/library?governorate=deir-ez-zor&type=daily&page_size=100").get_json()
        dez_titles = [item["title"] for item in dez_listing["documents"]]
        self.assertIn("Example Deir ez-Zor Daily Brief", dez_titles)
        self.assertNotIn("Example Syria note on Deir ez-Zor", dez_titles)
        syria_again = self.client.get("/portal/api/operations/library?region=Syria&type=daily&page_size=100").get_json()
        self.assertIn("Example Syria note on Deir ez-Zor", [item["title"] for item in syria_again["documents"]])
        stored = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "syria": {
                            "governorates": {
                                "al-hasakah": {"rating": "HIGH", "incident_count": 2},
                                "damascus": {"rating": "MEDIUM"},
                            }
                        }
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(stored.status_code, 200, stored.get_data(as_text=True))
        approved = self.client.post(
            "/api/v1/ops-room/governorate-ratings",
            data=json.dumps(
                {
                    "reference": "ESS-TRA-SYR-001 Rev 3.1",
                    "effective_date": "2026-12-20",
                    "ratings": [
                        {"governorate": "al-hasakah", "rating": "HIGH"},
                        {"governorate": "damascus", "rating": "MEDIUM"},
                    ],
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(approved.status_code, 200, approved.get_data(as_text=True))
        payload = self.client.get("/portal/api/operations").get_json()
        self.assertEqual(payload["area_data"]["syria"]["governorates"]["al-hasakah"]["rating"], "HIGH")
        self.assertEqual(payload["area_data"]["syria"]["governorates"]["al-hasakah"]["incident_count"], 2)
        self.assertNotIn("incident_count", payload["area_data"]["syria"]["governorates"]["damascus"])
        places = self.client.post(
            "/api/v1/ops-room",
            data=json.dumps(
                {
                    "mode": "merge",
                    "areas": {
                        "syria": {
                            "places": [{"name": "Homs", "rating": "MEDIUM", "count": 4}],
                            "ratings": [{"place": "Suwayda", "rating": "EXTREME"}],
                        }
                    },
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(places.status_code, 200, places.get_data(as_text=True))
        approved_places = self.client.post(
            "/api/v1/ops-room/governorate-ratings",
            data=json.dumps(
                {
                    "reference": "ESS-TRA-SYR-001 Rev 3.1",
                    "effective_date": "2026-12-20",
                    "ratings": [
                        {"governorate": "homs", "rating": "MEDIUM"},
                        {"governorate": "as-suwayda", "rating": "EXTREME"},
                    ],
                }
            ),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(approved_places.status_code, 200, approved_places.get_data(as_text=True))
        picked = self.client.get("/portal/api/operations").get_json()["area_data"]["syria"]["governorates"]
        self.assertEqual(picked["homs"]["rating"], "MEDIUM")
        self.assertEqual(picked["homs"]["incident_count"], 4)
        self.assertEqual(picked["as-suwayda"]["rating"], "EXTREME")
        self.assertEqual(picked["al-hasakah"]["incident_count"], 2)
        operations = self.client.get("/operations").get_data(as_text=True)
        admin = self.client.get("/admin/ops").get_data(as_text=True)
        self.assertIn('id="governorates-section"', operations)
        self.assertIn('id="ops-governorates"', admin)
        self.assertLess(operations.find('id="briefs-section"'), operations.find('id="governorates-section"'))
        self.assertIn('data-area="dez"', operations)
        ops_js = self.client.get("/static/portal/operations.js").get_data(as_text=True)
        admin_js = self.client.get("/static/portal/ops.js").get_data(as_text=True)
        self.assertIn("showDezOnMainGrid", ops_js)
        self.assertIn('id !== "dez"', ops_js)
        self.assertIn('selectArea("dez")', ops_js)
        self.assertIn('"dez"', ops_js)
        self.assertIn("RING_COUNTRIES", ops_js)
        self.assertIn('selectOpsArea("dez")', admin_js)
        self.assertIn("Back to Syria", operations)
        self.assertIn("Back to Syria", admin)
        self.assertNotIn('id="governorate-rating"', operations)
        self.assertIn("governorate-centre", operations)
        self.assertIn("34D399", ops_js)

        clients = self.client.post(
            "/api/v1/ops-room/clients",
            data=json.dumps({"name": "Example DeZ Client", "entity": "Emerald Solutions Syria", "areas": ["Deir ez-Zor"]}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(clients.status_code, 200, clients.get_data(as_text=True))
        created = self._create_viewer("dez-only@example.test").get_json()
        mapped = self.client.post(
            "/api/v1/ops-room/viewer-clients",
            data=json.dumps({"email": "dez-only@example.test", "client_slug": "example-dez-client"}),
            content_type="application/json",
            headers=API_HEADERS,
        )
        self.assertEqual(mapped.status_code, 200, mapped.get_data(as_text=True))
        self._set_password(created["set_password_url"])
        self.client.get("/portal/logout")
        self._login("dez-only@example.test", "viewer-test-password")
        scoped = self.client.get("/portal/api/operations").get_json()
        self.assertEqual(scoped["viewer"]["area_ids"], ["dez"])
        self.assertIn("dez", scoped["area_data"])
        self.assertNotIn("syria", scoped["area_data"])
        dez_docs = self.client.get("/portal/api/operations/library?region=Deir%20ez-Zor&type=daily&governorate=deir-ez-zor").get_json()
        self.assertIn("Example Deir ez-Zor Daily Brief", [item["title"] for item in dez_docs["documents"]])
        syria_denied = self.client.get("/portal/api/operations/library?governorate=Al-Hasakah&type=daily").get_json()
        self.assertEqual(syria_denied["documents"], [])


if __name__ == "__main__":
    unittest.main()
