"""Iraq map overlay layers: static assets, FCDO notes, and page wiring."""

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
MAPS = ROOT / "static" / "portal" / "maps"


class IraqMapLayerTests(unittest.TestCase):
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
        signed = self.client.post(
            "/portal/login",
            data={"email": "dawn@example.test", "password": "admin-test-password", "tenant": "emerald", "next": "/iraq"},
            follow_redirects=False,
        )
        self.assertEqual(signed.status_code, 302)

    def test_admin_assets_are_simplified_and_attributed(self):
        adm1 = json.loads((MAPS / "iraq-adm1.geojson").read_text(encoding="utf-8"))
        adm2 = json.loads((MAPS / "iraq-adm2.geojson").read_text(encoding="utf-8"))
        self.assertEqual(len(adm1["features"]), 18)
        self.assertEqual(len(adm2["features"]), 101)
        names = [feature["properties"]["name"] for feature in adm1["features"]]
        self.assertIn("Salah al-Din", names)
        self.assertIn("Nineveh", names)
        self.assertEqual(
            {feature["properties"]["name"] for feature in adm1["features"] if feature["properties"]["kurdistan_region"]},
            {"Duhok", "Erbil", "Sulaymaniyah"},
        )
        self.assertTrue(any(feature["properties"].get("halabja") for feature in adm2["features"]))
        self.assertEqual(adm1["licence"], "CC BY-IGO")
        self.assertIn("OCHA", adm1["attribution"])
        self.assertLess((MAPS / "iraq-adm1.geojson").stat().st_size, 120_000)
        self.assertLess((MAPS / "iraq-adm2.geojson").stat().st_size, 200_000)

    def test_fcdo_json_is_maintainable_and_dated(self):
        payload = json.loads((MAPS / "iraq-fcdo-zones.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["source_url"], "https://www.gov.uk/foreign-travel-advice/iraq")
        self.assertEqual(payload["as_of"], "2027-01-01")
        self.assertEqual(payload["advice_updated"], "2026-12-22")
        self.assertIn("Open Government Licence", payload["licence"])
        self.assertEqual({feature["properties"]["level"] for feature in payload["features"]}, {"all-travel", "all-but-essential"})
        self.assertTrue(payload["areas"]["all_travel"])
        self.assertTrue(payload["how_to_update"])

    def test_energy_and_article140_assets(self):
        energy = json.loads((MAPS / "iraq-energy.geojson").read_text(encoding="utf-8"))
        names = {feature["properties"]["name"] for feature in energy["features"]}
        for required in (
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
            self.assertIn(required, names)
        self.assertIn("ODbL", energy["licence"])
        article = json.loads((MAPS / "iraq-article140.geojson").read_text(encoding="utf-8"))
        self.assertEqual(article["label"], "indicative")
        self.assertEqual(
            [feature["properties"]["name"] for feature in article["features"]],
            ["Kirkuk", "Sinjar", "Nineveh Plains", "Makhmour", "Khanaqin", "Tuz Khurmatu"],
        )
        self.assertTrue(all(feature["properties"]["label"] == "indicative" for feature in article["features"]))

    def test_iraq_and_operations_pages_load_the_layer_assets(self):
        self._login()
        iraq = self.client.get("/iraq")
        self.assertEqual(iraq.status_code, 200)
        html = iraq.get_data(as_text=True)
        self.assertIn("/static/portal/iraq-map-layers.js", html)
        self.assertIn("/static/portal/iraq-map-layers.css", html)
        operations = self.client.get("/operations")
        self.assertEqual(operations.status_code, 200)
        ops_html = operations.get_data(as_text=True)
        self.assertIn("/static/portal/iraq-map-layers.js", ops_html)
        self.assertNotIn("iraq-governorates.js", ops_html)
        for path in (
            "/static/portal/maps/iraq-adm1.geojson",
            "/static/portal/maps/iraq-adm2.geojson",
            "/static/portal/maps/iraq-fcdo-zones.json",
            "/static/portal/maps/iraq-energy.geojson",
            "/static/portal/maps/iraq-article140.geojson",
            "/static/portal/iraq-map-layers.js",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)

    def test_other_country_pages_stay_intact(self):
        self._login()
        for path, marker in (("/syria", 'data-site="syria"'), ("/ksa", 'data-site="ksa"'), ("/sudan", 'data-site="sudan"'), ("/kenya", 'data-site="kenya"')):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200, path)
            self.assertIn(marker, page.get_data(as_text=True))
