import unittest
from pathlib import Path

import portal_clients
import portal_config
import portal_library
import portal_ops
import portal_ops_home
import portal_ops_room

ROOT = Path(__file__).resolve().parents[1]
TEHRAN = (35.69, 51.39)
JERUSALEM = (31.78, 35.22)
GAZA = (31.50, 34.47)
WEST_BANK = (31.90, 35.20)
GOLAN = (33.00, 35.75)


class IranIsraelCountryTest(unittest.TestCase):
    def test_registration_assets_and_reports(self):
        html = (ROOT / "static/portal/operations.html").read_text()
        ops_html = (ROOT / "static/portal/ops.html").read_text()
        silhouettes = (ROOT / "static/portal/country-silhouettes.js").read_text()
        slots = portal_clients.country_report_slots("emerald", [])

        self.assertEqual(portal_ops._area_id("iran"), "iran")
        self.assertEqual(portal_ops._area_id("ir"), "iran")
        self.assertEqual(portal_ops._area_id("israel"), "israel")
        self.assertEqual(portal_ops._area_id("il"), "israel")
        self.assertEqual(portal_ops.DEFAULT_AREA_RATINGS["iran"], "HIGH")
        self.assertEqual(portal_ops.DEFAULT_AREA_RATINGS["israel"], "HIGH")
        self.assertEqual(portal_ops.NEW_COUNTRY_BOUNDS["iran"], (25.0, 39.8, 44.0, 63.4))
        self.assertEqual(portal_ops.NEW_COUNTRY_BOUNDS["israel"], (29.45, 33.35, 34.2, 35.9))
        self.assertTrue(portal_ops.new_country_coordinates_ok("iran", TEHRAN))
        self.assertTrue(portal_ops.new_country_coordinates_ok("israel", JERUSALEM))
        self.assertTrue(portal_ops.new_country_coordinates_ok("israel", GAZA))
        self.assertTrue(portal_ops.new_country_coordinates_ok("israel", WEST_BANK))
        self.assertTrue(portal_ops.new_country_coordinates_ok("israel", GOLAN))
        self.assertFalse(portal_ops.new_country_coordinates_ok("iran", (60.0, -100.0)))
        self.assertIn(("iran", "Iran"), portal_ops.AREAS)
        self.assertIn(("israel", "Israel"), portal_ops.AREAS)
        self.assertLess(portal_ops.PRIMARY_AREA_ORDER.index("iran"), portal_ops.PRIMARY_AREA_ORDER.index("me"))
        self.assertLess(portal_ops.PRIMARY_AREA_ORDER.index("israel"), portal_ops.PRIMARY_AREA_ORDER.index("me"))

        for area, name, code in (("iran", "Iran", "ir"), ("israel", "Israel", "il")):
            self.assertIn(f'data-area="{area}"', html)
            self.assertIn(f'data-area="{area}"', ops_html)
            self.assertIn(f'value="{area}"', html)
            self.assertIn(name, html)
            for suffix in (".svg", ".webp", "-sm.webp"):
                self.assertTrue((ROOT / "static/portal/flags" / f"{code}{suffix}").is_file())
            self.assertIn(f'"{area}"', silhouettes)
            self.assertEqual(
                {s["doc_type"] for s in slots if s["country"] == name},
                {"daily", "weekly", "monthly", "risk assessment", "situation report"},
            )
            self.assertTrue(portal_ops_home.document_matches_area({"region": name}, area))
        self.assertEqual(portal_config.normalize_region("ir"), "Iran")
        self.assertEqual(portal_library.REGION_ALIASES["isr"], "Israel")

    def test_live_events_route_to_iran_and_israel(self):
        self.assertIn("iran", portal_ops.classify_live_event({"title": "Incident in Tehran"}))
        self.assertIn("me", portal_ops.classify_live_event({"title": "Incident in Tehran"}))
        self.assertIn("israel", portal_ops.classify_live_event({"title": "Incident in Jerusalem"}))
        self.assertIn("israel", portal_ops.classify_live_event({"title": "Incident in Gaza"}))
        self.assertIn("israel", portal_ops.classify_live_event({"title": "Incident in the West Bank"}))
        self.assertIn("israel", portal_ops.classify_live_event({"title": "Incident in the Golan Heights"}))
        self.assertIn("iran", portal_ops.classify_live_event({"title": "Incident reported", "country": "Iran"}))
        self.assertIn("israel", portal_ops.classify_live_event({"title": "Incident reported", "country": "Israel"}))
        self.assertIn("me", portal_ops.classify_live_event({"title": "Incident reported", "country": "Israel"}))

    def test_merge_keeps_existing_area_and_default_ratings(self):
        current = portal_ops_room.merge_content(
            None,
            {"mode": "merge", "areas": {"kenya": {"rating": "HIGH", "rating_note": "Existing assessment"}}},
        )
        merged = portal_ops_room.merge_content(
            current,
            {"mode": "merge", "areas": {"iran": {"rating": "HIGH"}, "israel": {"rating": "HIGH"}}},
        )
        self.assertEqual(merged["areas"]["kenya"], current["areas"]["kenya"])
        empty = portal_ops_room.room_payload("emerald")
        self.assertEqual(empty["area_data"]["iran"]["rating"], "HIGH")
        self.assertEqual(empty["area_data"]["israel"]["rating"], "HIGH")
        self.assertEqual(next(item["name"] for item in empty["areas"] if item["id"] == "iran"), "Iran")
        self.assertEqual(next(item["name"] for item in empty["areas"] if item["id"] == "israel"), "Israel")

    def test_frontend_clock_and_bounds(self):
        operations = (ROOT / "static/portal/operations.js").read_text()
        ops = (ROOT / "static/portal/ops.js").read_text()
        for source in (operations, ops):
            self.assertIn("iran: [[25.1, 44.1], [39.7, 63.3]]", source)
            self.assertIn("israel: [[29.48, 34.18], [33.34, 35.92]]", source)
            self.assertIn('padding: [8, 8], maxZoom: 8', source)
            self.assertIn('iran: "🇮🇷"', source)
            self.assertIn('israel: "🇮🇱"', source)
            self.assertIn('iran: ["ir"]', source)
            self.assertIn('israel: ["il"]', source)
            self.assertIn('timeZone: "Asia/Tehran", label: "Tehran"', source)
            self.assertIn('timeZone: "Asia/Jerusalem", label: "Jerusalem"', source)
        self.assertIn('ir: "iran"', ops)
        self.assertIn('il: "israel"', ops)
        self.assertIn('iran: "ir"', operations)
        self.assertIn('israel: "il"', operations)
        self.assertIn('iran: "ir"', ops)
        self.assertIn('israel: "il"', ops)

    def test_israel_map_draws_gaza_and_west_bank_from_filed_ratings(self):
        html = (ROOT / "static/portal/operations.html").read_text()
        ops_html = (ROOT / "static/portal/ops.html").read_text()
        script = (ROOT / "static/portal/israel-layers.js").read_text()
        operations = (ROOT / "static/portal/operations.js").read_text()
        ops = (ROOT / "static/portal/ops.js").read_text()
        boundaries = (ROOT / "data/israel-layers/gaza-west-bank.geojson").read_text()
        readme = (ROOT / "data/israel-layers/README.md").read_text()

        self.assertIn("/static/portal/israel-layers.js", html)
        self.assertIn("/static/portal/israel-layers.js", ops_html)
        self.assertIn("EmeraldIsraelLayers.sync", operations)
        self.assertIn("EmeraldIsraelLayers.sync", ops)
        self.assertIn('areaData("israel").ratings', operations)
        self.assertIn('areaData("israel").ratings', ops)
        self.assertIn("#F5F7F5", script)
        self.assertIn("weight: 3", script)
        self.assertIn("#000000", script)
        self.assertIn("#FF0000", script)
        self.assertIn("geoBoundaries", script)
        self.assertIn("geoBoundaries", readme)
        self.assertIn("CC BY 4.0", readme)
        self.assertIn('"name":"Gaza"', boundaries)
        self.assertIn('"name":"West Bank"', boundaries)
        self.assertIn("gauge-flag", ops)
        self.assertIn("invalidateSize({ pan: false })", operations)
        self.assertIn("invalidateSize({ pan: false })", ops)
        self.assertNotIn(":", "Gaza and West Bank boundaries from geoBoundaries CC BY 4.0")


if __name__ == "__main__":
    unittest.main()
