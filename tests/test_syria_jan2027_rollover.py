"""Syria brief tabs group by month, keep January 2027 visible, and roll over automatically."""

from __future__ import annotations

import io
import os
import subprocess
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

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}
ROOT = Path(__file__).resolve().parents[1]


class SyriaJan2027RolloverTests(unittest.TestCase):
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
        self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/operations"},
        )

    def _upload(self, **overrides):
        meta = {
            "tenant": "emerald",
            "title": "Example Syria Daily",
            "region": "Syria",
            "doc_type": "daily",
            "document_date": "2026-12-28",
            "filename": "example.pdf",
        }
        meta.update(overrides)
        data = dict(meta)
        data["file"] = (io.BytesIO(MINIMAL_PDF), meta["filename"])
        return self.client.post("/api/v1/library", data=data, headers=API_HEADERS)

    def test_month_labels_come_from_document_dates_and_include_upcoming_january(self):
        december = self._upload(title="Example Syria Daily December", document_date="2026-12-18", filename="syria-dec.pdf")
        january = self._upload(title="Example Syria Daily January", document_date="2027-01-04", filename="syria-jan.pdf")
        tra = self._upload(
            title="Example Syria TRA December",
            doc_type="risk assessment",
            document_date="2026-12-12",
            filename="syria-tra-dec.pdf",
        )
        hama = self._upload(
            title="Example Hama Daily December",
            document_date="2026-12-09",
            governorate="Hama",
            filename="hama-dec.pdf",
        )
        for response in (december, january, tra, hama):
            self.assertEqual(response.status_code, 201, response.get_data(as_text=True))

        daily = self.client.get("/portal/api/operations/library?region=Syria&type=daily&page_size=100").get_json()
        months = sorted({str(item["document_date"])[:7] for item in daily["documents"]})
        self.assertEqual(months, ["2026-12", "2027-01"])
        self.assertEqual(daily["documents"][0]["title"], "Example Syria Daily January")

        risk = self.client.get("/portal/api/operations/library?region=Syria&type=risk%20assessment&page_size=100").get_json()
        self.assertEqual([item["title"] for item in risk["documents"]], ["Example Syria TRA December"])

        helper = (ROOT / "static/portal/brief-months.js").read_text(encoding="utf-8")
        operations = self.client.get("/operations").get_data(as_text=True)
        admin = self.client.get("/admin/ops").get_data(as_text=True)
        ops_js = (ROOT / "static/portal/operations.js").read_text(encoding="utf-8")
        admin_js = (ROOT / "static/portal/ops.js").read_text(encoding="utf-8")
        self.assertIn('id="country-month"', operations)
        self.assertIn('id="ops-country-month"', admin)
        self.assertIn("brief-months.js", operations)
        self.assertIn("brief-months.js", admin)
        self.assertIn("includeUpcoming: true", ops_js)
        self.assertIn("includeUpcoming: true", admin_js)
        self.assertIn('state.area === "syria"', ops_js)
        self.assertIn('kind === "risk assessment"', helper)
        self.assertIn("briefs will appear here once issued.", helper)
        self.assertIn("assessments will appear here once issued.", helper)
        self.assertIn("Asia/Damascus", helper)
        self.assertNotIn("January 2027", helper)
        self.assertNotIn("Month:", operations)
        self.assertNotIn("Month:", admin)
        self.assertNotIn("Show more", ops_js)

        script = r"""
const api = require("./static/portal/brief-months.js");
const december = new Date("2026-12-31T12:00:00Z");
const january = new Date("2027-01-01T00:30:00Z");
if (api.monthHeading("2026-12") !== "December 2026") throw new Error("December label");
if (api.monthHeading("2027-01") !== "January 2027") throw new Error("January label");
if (api.damascusMonthKey(december) !== "2026-12") throw new Error("Damascus December");
if (api.upcomingMonthKeys(december).join(",") !== "2027-01,2026-12") throw new Error("upcoming December");
if (api.damascusMonthKey(january) !== "2027-01") throw new Error("Damascus January");
if (api.upcomingMonthKeys(january).join(",") !== "2027-02,2027-01") throw new Error("rollover February");
const options = api.monthOptions(
  [{ document_date: "2026-12-18" }, { document_date: "2026-11-02" }],
  { includeUpcoming: true, now: december }
);
if (options.map((item) => item.key).join(",") !== "2027-01,2026-12,2026-11") throw new Error("option order");
if (options[0].label !== "January 2027 (0)") throw new Error("empty January option");
if (api.defaultMonth(options) !== "2026-12") throw new Error("default newest issued month");
if (api.emptyMonthNote("2027-01", "daily") !== "January 2027 briefs will appear here once issued.") throw new Error("daily note");
if (api.emptyMonthNote("2027-01", "risk assessment") !== "January 2027 assessments will appear here once issued.") throw new Error("tra note");
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


if __name__ == "__main__":
    unittest.main()
