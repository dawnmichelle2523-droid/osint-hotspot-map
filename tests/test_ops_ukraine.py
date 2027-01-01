import unittest
from pathlib import Path

import portal_clients
import portal_config
import portal_library
import portal_ops
import portal_ops_home
import portal_ops_room

ROOT = Path(__file__).resolve().parents[1]
KYIV = (50.45, 30.52)


class UkraineCountryTest(unittest.TestCase):
    def test_registration_assets_and_reports(self):
        html = (ROOT / "static/portal/operations.html").read_text()
        ops_html = (ROOT / "static/portal/ops.html").read_text()
        silhouettes = (ROOT / "static/portal/country-silhouettes.js").read_text()
        slots = portal_clients.country_report_slots("emerald", [])

        self.assertEqual(portal_ops._area_id("ukraine"), "ukraine")
        self.assertEqual(portal_ops._area_id("ua"), "ukraine")
        self.assertEqual(portal_ops._area_id("ukr"), "ukraine")
        self.assertEqual(portal_ops._area_id("ukrainian"), "ukraine")
        self.assertEqual(portal_ops.AREA_NAMES["ukraine"], "Ukraine")
        self.assertEqual(portal_ops.DEFAULT_AREA_RATINGS["ukraine"], "EXTREME")
        self.assertEqual(portal_ops.NEW_COUNTRY_BOUNDS["ukraine"], (44.1, 52.6, 22.0, 40.4))
        self.assertTrue(portal_ops.new_country_coordinates_ok("ukraine", KYIV))
        self.assertFalse(portal_ops.new_country_coordinates_ok("ukraine", (60.0, -100.0)))
        self.assertIn(("ukraine", "Ukraine"), portal_ops.AREAS)
        self.assertIn(("ukraine", "Ukraine"), portal_ops.AREAS)
        self.assertEqual(portal_ops.AREAS[-1], ("hormuz", "Strait of Hormuz"))
        self.assertIn("ukraine", portal_ops.PRIMARY_AREA_ORDER)
        self.assertLess(
            portal_ops.PRIMARY_AREA_ORDER.index("ukraine"),
            portal_ops.PRIMARY_AREA_ORDER.index("me"),
        )

        self.assertIn('data-area="ukraine"', html)
        self.assertIn('data-area="ukraine"', ops_html)
        self.assertIn('value="ukraine"', html)
        self.assertIn("Ukraine", html)
        for suffix in (".svg", ".webp", "-sm.webp"):
            self.assertTrue((ROOT / "static/portal/flags" / f"ua{suffix}").is_file())
        self.assertIn('"ukraine"', silhouettes)
        self.assertEqual(
            {s["doc_type"] for s in slots if s["country"] == "Ukraine"},
            {"daily", "weekly", "monthly", "risk assessment", "situation report"},
        )
        self.assertTrue(portal_ops_home.document_matches_area({"region": "Ukraine"}, "ukraine"))
        self.assertEqual(portal_config.normalize_region("ua"), "Ukraine")
        self.assertEqual(portal_library.REGION_ALIASES["ukr"], "Ukraine")

    def test_live_events_route_to_ukraine(self):
        self.assertEqual(portal_ops.classify_live_event({"title": "Incident in Kyiv"}), ["ukraine"])
        self.assertEqual(portal_ops.classify_live_event({"title": "Incident in Kharkiv"}), ["ukraine"])
        self.assertEqual(
            portal_ops.classify_live_event({"title": "Incident reported", "country": "Ukraine"}),
            ["ukraine"],
        )
        self.assertEqual(
            portal_ops.classify_live_event({"title": "Incident reported", "country": "UA"}),
            ["ukraine"],
        )

    def test_merge_keeps_existing_area_and_default_rating(self):
        current = portal_ops_room.merge_content(
            None,
            {"mode": "merge", "areas": {"kenya": {"rating": "HIGH", "rating_note": "Existing assessment"}}},
        )
        merged = portal_ops_room.merge_content(
            current,
            {"mode": "merge", "areas": {"ukraine": {"rating": "EXTREME"}}},
        )
        self.assertEqual(merged["areas"]["kenya"], current["areas"]["kenya"])
        self.assertEqual(merged["areas"]["ukraine"]["rating"], "EXTREME")

        empty = portal_ops_room.room_payload("emerald")
        ukraine = next(item for item in empty["areas"] if item["id"] == "ukraine")
        self.assertEqual(ukraine["name"], "Ukraine")
        self.assertEqual(empty["area_data"]["ukraine"]["rating"], "EXTREME")

    def test_frontend_clock_and_bounds(self):
        operations = (ROOT / "static/portal/operations.js").read_text()
        ops = (ROOT / "static/portal/ops.js").read_text()
        for source in (operations, ops):
            self.assertIn('ukraine: [[44.2, 22.1], [52.4, 40.3]]', source)
            self.assertIn('ukraine: "🇺🇦"', source)
            self.assertIn('ukraine: ["ua"]', source)
            self.assertIn('timeZone: "Europe/Kyiv", label: "Kyiv"', source)
        self.assertIn('ua: "ukraine"', ops)
        self.assertIn('kiev: "ukraine"', ops)


if __name__ == "__main__":
    unittest.main()
