"""Claude.ai remote MCP connector coverage for /mcp."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["DISABLE_BACKGROUND"] = "1"
os.environ["DISABLE_HISTORICAL_SYNC"] = "1"
os.environ["SESSION_SECRET"] = "portal-test-session-secret"
os.environ["PORTAL_API_KEY"] = "portal-test-api-key"
os.environ["PORTAL_STORAGE"] = "local"
for _name in ("PREVIEW_PASSWORD", "BASIC_AUTH_PASSWORD", "RESEND_API_KEY"):
    os.environ.pop(_name, None)

import app as app_module
import portal_store

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
AUTH = {"Authorization": "Bearer portal-test-api-key", "Accept": "application/json, text/event-stream"}


class PortalMcpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        portal_store.reset_for_tests(Path(cls._tmpdir.name))
        app_module.app.testing = True
        cls.client = app_module.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def setUp(self):
        portal_store.reset_for_tests(Path(self._tmpdir.name))
        self.client = app_module.app.test_client()

    def _rpc(self, method, params=None, rpc_id=1, headers=None):
        body = {"jsonrpc": "2.0", "id": rpc_id, "method": method}
        if params is not None:
            body["params"] = params
        return self.client.post("/mcp", data=json.dumps(body), content_type="application/json", headers=headers or AUTH)

    def test_mcp_requires_bearer_token(self):
        response = self.client.post(
            "/mcp",
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_initialize_and_tools_list(self):
        initialized = self._rpc(
            "initialize",
            {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "claude.ai", "version": "1"}},
        )
        self.assertEqual(initialized.status_code, 200, initialized.get_data(as_text=True))
        payload = initialized.get_json()
        self.assertEqual(payload["result"]["serverInfo"]["name"], "emerald-solutions-portal")
        self.assertIn("tools", payload["result"]["capabilities"])
        self.assertTrue(initialized.headers.get("Mcp-Session-Id"))
        listed = self._rpc("tools/list", {})
        names = [tool["name"] for tool in listed.get_json()["result"]["tools"]]
        self.assertEqual(names, ["publish_report", "list_reports", "approve_and_publish_report"])

    def test_publish_report_and_list_reports_tools(self):
        published = self._rpc(
            "tools/call",
            {
                "name": "publish_report",
                "arguments": {
                    "tenant": "emerald",
                    "region": "Sudan",
                    "tier": "Daily Brief",
                    "report_date": "2026-12-26",
                    "title": "Sudan daily",
                    "headlines": ["Khartoum update", "Aid corridor", "Outlook"],
                    "pdf_base64": base64.b64encode(MINIMAL_PDF).decode("ascii"),
                    "filename": "sudan-daily.pdf",
                    "status": "draft",
                    "notify_subscribers": False,
                },
            },
        )
        self.assertEqual(published.status_code, 200, published.get_data(as_text=True))
        result = published.get_json()["result"]
        self.assertFalse(result["isError"])
        structured = result["structuredContent"]
        self.assertTrue(structured["ok"])
        self.assertTrue(structured["report_id"])
        self.assertIn("portal_link", structured)
        listed = self._rpc("tools/call", {"name": "list_reports", "arguments": {"tenant": "emerald", "status": "draft"}})
        reports = listed.get_json()["result"]["structuredContent"]["reports"]
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["title"], "Sudan daily")
        approved = self._rpc(
            "tools/call",
            {"name": "approve_and_publish_report", "arguments": {"report_id": structured["report_id"], "notify_subscribers": False}},
        )
        self.assertEqual(approved.get_json()["result"]["structuredContent"]["status"], "published")

    def test_publish_report_accepts_optional_briefing_fields(self):
        published = self._rpc(
            "tools/call",
            {
                "name": "publish_report",
                "arguments": {
                    "tenant": "emerald",
                    "region": "Syria",
                    "tier": "Daily Brief",
                    "report_date": "2026-12-26",
                    "title": "Syria daily",
                    "headlines": ["One", "Two", "Three"],
                    "pdf_base64": base64.b64encode(MINIMAL_PDF).decode("ascii"),
                    "filename": "syria-daily.pdf",
                    "status": "draft",
                    "notify_subscribers": False,
                    "risk_rating": "HIGH RISK",
                    "kpis": [{"value": "14", "label": "Incidents"}],
                    "movement": "Daylight-only.",
                },
            },
        )
        self.assertEqual(published.status_code, 200, published.get_data(as_text=True))
        structured = published.get_json()["result"]["structuredContent"]
        self.assertTrue(structured["ok"])
        stored = portal_store.get_report(structured["report_id"])
        self.assertEqual(stored["risk_rating"], "HIGH RISK")
        self.assertEqual(stored["kpis"][0]["label"], "Incidents")
        self.assertEqual(stored["movement"], "Daylight-only.")

    def test_query_token_is_accepted_for_operator_scripts(self):
        response = self.client.post(
            "/mcp?token=portal-test-api-key",
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["result"], {})
        alias = self.client.post(
            "/mcp?api_key=portal-test-api-key",
            data=json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            content_type="application/json",
        )
        self.assertEqual(alias.status_code, 200)
        names = [tool["name"] for tool in alias.get_json()["result"]["tools"]]
        self.assertIn("publish_report", names)

    def test_options_preflight_and_get_mcp(self):
        preflight = self.client.open("/mcp", method="OPTIONS", headers={"Origin": "https://claude.ai"})
        self.assertEqual(preflight.status_code, 204)
        self.assertEqual(preflight.headers.get("Access-Control-Allow-Origin"), "https://claude.ai")
        self.assertIn("POST", preflight.headers.get("Access-Control-Allow-Methods", ""))
        denied = self.client.get("/mcp")
        self.assertEqual(denied.status_code, 401)
        info = self.client.get("/mcp?token=portal-test-api-key")
        self.assertEqual(info.status_code, 200)
        body = info.get_json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["transport"], "streamable-http")
        initialized = self.client.post(
            "/mcp?token=portal-test-api-key",
            data=json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            content_type="application/json",
        )
        self.assertEqual(initialized.status_code, 202)
