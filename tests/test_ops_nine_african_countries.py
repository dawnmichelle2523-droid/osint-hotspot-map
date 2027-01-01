
import unittest
from pathlib import Path

import portal_clients
import portal_ops
import portal_ops_home
import portal_ops_room

ROOT = Path(__file__).resolve().parents[1]

COUNTRIES = {
    "ethiopia": ("Ethiopia", "et", (9.03, 38.74)),
    "cameroon": ("Cameroon", "cm", (3.87, 11.52)),
    "cotedivoire": ("Ivory Coast", "ci", (5.36, -4.01)),
    "senegal": ("Senegal", "sn", (14.71, -17.46)),
    "madagascar": ("Madagascar", "mg", (-18.88, 47.51)),
    "egypt": ("Egypt", "eg", (30.04, 31.24)),
    "nigeria": ("Nigeria", "ng", (9.06, 7.49)),
    "benin": ("Benin", "bj", (6.37, 2.39)),
    "rwanda": ("Rwanda", "rw", (-1.95, 30.06)),
}


class NineAfricanCountriesTest(unittest.TestCase):
    def test_registration_assets_and_reports(self):
        slots = portal_clients.country_report_slots("emerald", [])
        html = (ROOT / "static/portal/operations.html").read_text()
        for area, (name, code, point) in COUNTRIES.items():
            with self.subTest(area=area):
                self.assertEqual(portal_ops._area_id(area), area)
                self.assertEqual(portal_ops.AREA_NAMES[area], name)
                self.assertTrue(portal_ops.new_country_coordinates_ok(area, point))
                self.assertFalse(portal_ops.new_country_coordinates_ok(area, (60.0, -100.0)))
                self.assertIn(f'data-area="{area}"', html)
                for suffix in (".svg", ".webp", "-sm.webp"):
                    self.assertTrue((ROOT / "static/portal/flags" / f"{code}{suffix}").is_file())
                self.assertEqual(
                    {s["doc_type"] for s in slots if s["country"] == name},
                    {"daily", "weekly", "monthly", "risk assessment", "situation report"},
                )
                self.assertTrue(portal_ops_home.document_matches_area({"region": name}, area))

    def test_ivory_coast_and_joint_page(self):
        self.assertIn("mali", portal_ops.AREA_IDS)
        self.assertEqual(portal_ops.classify_live_event({"title": "Incident in Abidjan"}), ["cotedivoire"])
        self.assertEqual(portal_ops.classify_live_event({"title": "Incident in Bamako"}), ["mali"])
        self.assertEqual(portal_ops.classify_live_event({"title": "Mali and Ivory Coast border incident"}), ["mali"])
        self.assertEqual(portal_ops.classify_live_event({"title": "Incident reported", "country": "Ivory Coast"}), ["cotedivoire"])

    def test_benin_and_benin_city(self):
        self.assertEqual(portal_ops.classify_live_event({"title": "Robbery in Benin City"}), ["nigeria"])
        self.assertEqual(portal_ops.classify_live_event({"title": "Robbery in Cotonou, Benin"}), ["benin"])

    def test_merge_keeps_existing_area(self):
        current = portal_ops_room.merge_content(None, {"mode": "merge", "areas": {"kenya": {"rating": "HIGH", "rating_note": "Existing assessment"}}})
        merged = portal_ops_room.merge_content(current, {"mode": "merge", "areas": {a: {"rating": "MEDIUM"} for a in COUNTRIES}})
        self.assertEqual(merged["areas"]["kenya"], current["areas"]["kenya"])
        for area in COUNTRIES:
            self.assertEqual(merged["areas"][area]["rating"], "MEDIUM")
