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
import portal_ops_room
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
        signed = self._login("boss@example.test", "viewer-test-password", "/portal/admin")
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/operations"))
        room = self.client.get("/operations")
        self.assertEqual(room.status_code, 200)
        html = room.get_data(as_text=True)
        self.assertIn("Client operations room", html)
        self.assertIn("Daily risk ring", html)
        for banned in FORBIDDEN:
            self.assertNotIn(banned, html)
        for path in ("/admin/ops", "/admin/library", "/portal/admin", "/admin/reports"):
            self.assertEqual(self.client.get(path).status_code, 403, path)
        self.assertEqual(self.client.get("/portal/api/admin/ops").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/library").status_code, 403)
        self.assertEqual(self.client.post("/api/v1/reports", json={"title": "Nope"}).status_code, 403)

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


if __name__ == "__main__":
    unittest.main()
