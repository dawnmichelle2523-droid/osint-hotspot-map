"""In-app PDF viewers render sharply and keep range fetching."""

from __future__ import annotations

import unittest
from pathlib import Path


class PdfViewerSharpTests(unittest.TestCase):
    def test_viewers_render_for_display_density_and_keep_range_fetching(self):
        shared = Path("static/portal/pdf-viewer.js").read_text(encoding="utf-8")
        operations = Path("static/portal/operations-view.js").read_text(encoding="utf-8")
        admin = Path("static/portal/admin-library-view.js").read_text(encoding="utf-8")
        self.assertIn("devicePixelRatio", shared)
        self.assertIn("Fit width", shared)
        self.assertIn("Zoom in", shared)
        self.assertIn("Zoom out", shared)
        self.assertIn("IntersectionObserver", shared)
        self.assertNotIn("scale: 1.25", shared)
        self.assertNotIn("scale: 1.25", operations)
        self.assertNotIn("scale: 1.25", admin)
        self.assertIn("pdf-viewer.js", operations)
        self.assertIn("pdf-viewer.js", admin)
        self.assertIn("Range", operations)
        self.assertIn("Range", admin)
        self.assertNotIn(":", "Zoom in")
        self.assertNotIn("textLayer", shared)


if __name__ == "__main__":
    unittest.main()
