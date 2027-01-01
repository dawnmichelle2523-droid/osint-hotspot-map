"""Country dashboards follow the approved daily brief design."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CountryBriefRestyleTests(unittest.TestCase):
    def test_country_pages_load_the_brief_design(self):
        operations = (ROOT / "static/portal/operations.html").read_text(encoding="utf-8")
        admin = (ROOT / "static/portal/ops.html").read_text(encoding="utf-8")
        css = (ROOT / "static/portal/country-brief.css").read_text(encoding="utf-8")
        script = (ROOT / "static/portal/country-brief.js").read_text(encoding="utf-8")
        for page in (operations, admin):
            self.assertIn("/static/portal/country-brief.css", page)
            self.assertIn("/static/portal/country-brief.js", page)
        for colour in ("#07140F", "#10231B", "#CFE8DC", "#8FB8C9", "#E9EFEA", "#00B050", "#FFC000", "#FF0000", "#F5F7F5"):
            self.assertIn(colour, css)
        self.assertIn("Inter", css)
        self.assertIn("Normal movement", script)
        self.assertIn("Controlled movement", script)
        self.assertIn("Essential movement only", script)
        self.assertIn("All ratings steady", script)
        self.assertNotIn("GO WITH CONTROLS", script)
        self.assertNotIn("Playfair", css)

    def test_movement_wording_never_uses_go_with_controls(self):
        script = (ROOT / "static/portal/country-brief.js").read_text(encoding="utf-8")
        self.assertIn('return "Controlled movement"', script)
        self.assertNotIn("GO WITH CONTROLS", script)
