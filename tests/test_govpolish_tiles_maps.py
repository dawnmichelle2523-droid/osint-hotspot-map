"""Governorate tile labels, map pins, and incident coordinates."""

from __future__ import annotations

import unittest
from pathlib import Path


class GovpolishTilesMapsTests(unittest.TestCase):
    def test_tile_and_map_markup_hooks_are_present(self):
        ui = Path("static/portal/governorates-ui.js").read_text(encoding="utf-8")
        pins = Path("static/portal/map-pins.js").read_text(encoding="utf-8")
        operations = Path("static/portal/operations.js").read_text(encoding="utf-8")
        admin = Path("static/portal/ops.js").read_text(encoding="utf-8")
        css = Path("static/portal/ivory.css").read_text(encoding="utf-8")
        self.assertIn('count + " incidents"', ui)
        self.assertIn("governorate-period-line", ui)
        self.assertIn("white-space:nowrap", css)
        self.assertIn("else if (item && item.lat", ui)
        self.assertIn("governorateIcon", pins)
        self.assertIn("shape-circle governorate-pin", pins)
        self.assertIn("governorateIcon", operations)
        self.assertIn("governorateIcon", admin)
        self.assertIn("bindCluster", operations)
        self.assertIn("bindCluster", admin)
        self.assertIn("outlineStyle", operations)
        self.assertIn("outlineStyle", admin)
        self.assertNotIn('color: "#34D399"', operations)
        self.assertNotIn('color: "#34D399"', admin)


if __name__ == "__main__":
    unittest.main()
