"""Iraq overlay layers: GeoJSON exports, /iraq map controls, and Operations Room reuse."""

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
import portal_store

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ROOT / "data" / "iraq-layers"


class IraqLayerTests(unittest.TestCase):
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

    def _login(self):
        return self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/iraq"},
            follow_redirects=False,
        )

    def test_five_geojson_layers_and_fcdo_source_file(self):
        expected = {
            "01-admin-boundaries.geojson",
            "02-fcdo-travel-advice.geojson",
            "03-security-incidents.geojson",
            "04-oil-energy.geojson",
            "05-kurdistan-disputed-territories.geojson",
        }
        present = {path.name for path in LAYERS.glob("*.geojson")}
        self.assertEqual(present, expected)
        admin = json.loads((LAYERS / "01-admin-boundaries.geojson").read_text(encoding="utf-8"))
        adm1 = [item for item in admin["features"] if item["properties"]["admin_level"] == 1]
        adm2 = [item for item in admin["features"] if item["properties"]["admin_level"] == 2]
        self.assertEqual(len(adm1), 18)
        self.assertEqual(len(adm2), 101)
        names = {item["properties"]["name"] for item in adm1}
        self.assertIn("Salah al-Din", names)
        self.assertNotIn("Salah ad-Din", names)
        self.assertEqual(admin["properties"]["licence"], "Creative Commons Attribution for Intergovernmental Organisations (CC BY-IGO)")
        self.assertEqual(admin["properties"]["kurdistan_region"], ["Duhok", "Erbil", "Sulaymaniyah", "Halabja"])
        fcdo = json.loads((LAYERS / "02-fcdo-travel-advice.json").read_text(encoding="utf-8"))
        self.assertEqual(fcdo["source"], "https://www.gov.uk/foreign-travel-advice/iraq")
        self.assertEqual(fcdo["as_of"], "2026-12-22")
        self.assertEqual(fcdo["licence"], "Open Government Licence v3.0")
        energy = json.loads((LAYERS / "04-oil-energy.geojson").read_text(encoding="utf-8"))
        energy_names = {item["properties"]["name"] for item in energy["features"]}
        for name in (
            "Rumaila",
            "West Qurna",
            "Majnoon",
            "Zubair",
            "Kirkuk / Baba Gurgur",
            "Khor Mor",
            "Bai Hassan",
            "Khurmala",
            "Baiji refinery",
            "Basra oil terminal",
            "Kirkuk-Ceyhan pipeline",
        ):
            self.assertIn(name, energy_names)
        disputed = json.loads((LAYERS / "05-kurdistan-disputed-territories.geojson").read_text(encoding="utf-8"))
        self.assertTrue(all(item["properties"]["label"] == "indicative" for item in disputed["features"]))
        incidents = json.loads((LAYERS / "03-security-incidents.geojson").read_text(encoding="utf-8"))
        self.assertEqual(incidents["properties"]["layer"], "incidents")

    def test_iraq_page_and_operations_room_share_layer_controls(self):
        self._login()
        iraq = self.client.get("/iraq")
        self.assertEqual(iraq.status_code, 200)
        html = iraq.get_data(as_text=True)
        self.assertIn("/static/portal/iraq-layers.js", html)
        self.assertIn("/static/portal/iraq-layers.css", html)
        operations = self.client.get("/operations")
        self.assertEqual(operations.status_code, 200)
        ops_html = operations.get_data(as_text=True)
        self.assertIn("/static/portal/iraq-layers.js", ops_html)
        syria = self.client.get("/syria")
        self.assertEqual(syria.status_code, 200)
        self.assertIn('data-site="syria"', syria.get_data(as_text=True))
        script = (ROOT / "static" / "portal" / "iraq-layers.js").read_text(encoding="utf-8")
        self.assertIn("Base - governorates", script)
        self.assertIn("FCDO - advise against all travel", script)
        self.assertIn("#00B050", script)
        self.assertIn("#FFC000", script)
        self.assertIn("#FF0000", script)
        self.assertIn("#000000", script)
        self.assertIn("LOW - #00B050", script)
        self.assertNotIn("FCDO:", script)
        css = (ROOT / "static" / "portal" / "iraq-layers.css").read_text(encoding="utf-8")
        self.assertIn("#f6f3ec", css)
        self.assertIn("#00B050", css)

    def test_signed_in_user_can_download_layer_geojson(self):
        self._login()
        for name in (
            "01-admin-boundaries.geojson",
            "02-fcdo-travel-advice.geojson",
            "03-security-incidents.geojson",
            "04-oil-energy.geojson",
            "05-kurdistan-disputed-territories.geojson",
        ):
            response = self.client.get("/data/iraq-layers/" + name)
            self.assertEqual(response.status_code, 200, name)
            payload = json.loads(response.get_data(as_text=True))
            self.assertEqual(payload["type"], "FeatureCollection")


if __name__ == "__main__":
    unittest.main()
